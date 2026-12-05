"""Research lists (GET /medicines/{id}/research) and AI answers (POST /qa/ai).

No test here calls Gemini or PubMed: the AI pipeline is exercised with both
replaced by fakes, so what is pinned is this project's own behaviour -- which
sources are handed over, and that a citation to anything else never survives.
"""

import json
import os
import re
import unittest
from pathlib import Path
from unittest import mock

from hdi import ai_qa, api, gemini, literature, pubmed

ROOT = Path(__file__).resolve().parent.parent
LITERATURE = ROOT / "data" / "literature" / "literature.json"


@unittest.skipUnless(LITERATURE.exists(), "run scripts/fetch_literature.py first")
class LiteratureFileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(LITERATURE.read_text(encoding="utf-8"))

    def test_every_medicine_has_a_research_entry(self):
        herbs = sum(1 for k in self.doc["medicines"] if k.startswith("herb-"))
        drugs = sum(1 for k in self.doc["medicines"] if k.startswith("drug-"))
        self.assertEqual(herbs, 45)
        self.assertEqual(drugs, 18)

    def test_every_referenced_pmid_is_a_stored_pubmed_record(self):
        papers = self.doc["papers"]
        for medicine in self.doc["medicines"].values():
            ids = medicine["meta_analyses"] + medicine["clinical_trials"] + medicine["recent"]
            for row in medicine["conditions_studied"] + medicine.get("conditions_preclinical", []):
                ids += row["pmids"]
                self.assertGreaterEqual(row["paper_count"], len(row["pmids"]))
            for pmid in ids:
                self.assertIn(pmid, papers, f"{medicine['id']} points at unknown PMID {pmid}")

    def test_papers_carry_real_bibliographic_fields(self):
        for pmid, paper in self.doc["papers"].items():
            self.assertEqual(paper["pmid"], pmid)
            self.assertRegex(pmid, r"^\d{4,9}$")
            self.assertTrue(paper["title"], pmid)
            self.assertTrue(paper["journal"], pmid)
            self.assertIsInstance(paper["publication_types"], list)
            if paper["doi"]:
                self.assertTrue(paper["doi"].startswith("10."), pmid)

    def test_every_medicine_has_some_research(self):
        for medicine in self.doc["medicines"].values():
            self.assertGreater(medicine["counts"]["focused"], 0, medicine["id"])
            self.assertTrue(medicine["recent"], medicine["id"])


@unittest.skipUnless(LITERATURE.exists(), "run scripts/fetch_literature.py first")
class ResearchRouteTests(unittest.TestCase):
    def test_research_for_a_herb(self):
        status, body = api.handle("GET", "/medicines/herb-aloe-vera/research")
        self.assertEqual(status, 200)
        self.assertEqual(body["name"], "Aloe vera")
        self.assertTrue(body["conditions_studied"])
        paper = body["clinical_trials"][0]
        self.assertEqual(paper["pubmed_url"], f"https://pubmed.ncbi.nlm.nih.gov/{paper['pmid']}/")
        self.assertNotIn("abstract", paper)
        self.assertIn("not proof", body["note"])

    def test_research_for_a_drug(self):
        status, body = api.handle("GET", "/medicines/drug-amlodipine/research")
        self.assertEqual(status, 200)
        names = [c["name"] for c in body["conditions_studied"]]
        self.assertIn("Hypertension", names)

    def test_unknown_medicine_is_404(self):
        status, body = api.handle("GET", "/medicines/herb-nothing/research")
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "medicine_not_found")

    def test_post_is_not_allowed(self):
        status, _ = api.handle("POST", "/medicines/herb-aloe-vera/research", body={})
        self.assertEqual(status, 405)


def _paper(pmid, title="A trial", types=("Randomized Controlled Trial",)):
    return {
        "pmid": pmid, "title": title, "authors": ["Doe J"], "journal": "J Test",
        "journal_abbrev": "J Test", "year": 2020, "volume": "1", "issue": "1", "pages": "1-2",
        "doi": None, "pmcid": None, "publication_types": list(types), "conclusion": "It helped.",
        "conclusion_kind": "conclusion", "abstract": "Background. It helped.", "mesh": [],
    }


class CitationCheckTests(unittest.TestCase):
    def test_keeps_supplied_and_removes_invented_pmids(self):
        text = "Works [PMID:111111]. Also [PMID:999999]. Both [PMID:111111, PMID:222222]."
        cleaned, cited, removed = ai_qa._check_citations(text, {"111111", "222222"})
        self.assertEqual(cited, ["111111", "222222"])
        self.assertEqual(removed, ["999999"])
        self.assertNotIn("999999", cleaned)
        self.assertIn("[PMID:111111][PMID:222222]", cleaned)

    def test_list_positions_are_not_accepted_as_pmids(self):
        cleaned, cited, removed = ai_qa._check_citations("Helps [PMID:9, PMID:555555].", {"555555"})
        self.assertEqual(cited, ["555555"])
        self.assertEqual(removed, ["9"])
        self.assertEqual(cleaned, "Helps [PMID:555555].")

    def test_bare_pmid_mentions_are_checked_too(self):
        cleaned, cited, removed = ai_qa._check_citations("See PMID 123456 and PMID: 654321.", {"123456"})
        self.assertEqual(cited, ["123456"])
        self.assertEqual(removed, ["654321"])
        self.assertNotIn("654321", cleaned)


class AIAnswerTests(unittest.TestCase):
    def setUp(self):
        ai_qa._cache.clear()

    def test_no_key_is_503(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}):
            status, body = api.handle("POST", "/qa/ai", body={"question": "does garlic help blood pressure?"})
        self.assertEqual(status, 503)
        self.assertEqual(body["error"]["code"], "ai_unavailable")

    def test_validation(self):
        self.assertEqual(api.handle("POST", "/qa/ai", body={"question": ""})[0], 400)
        self.assertEqual(api.handle("POST", "/qa/ai", body={"question": "x" * 501})[0], 400)
        self.assertEqual(api.handle("POST", "/qa/ai", body={"q": "hi"})[0], 400)
        self.assertEqual(api.handle("GET", "/qa/ai")[0], 405)

    def test_red_flag_short_circuits_before_any_model_call(self):
        with mock.patch.object(gemini, "generate") as generate:
            status, body = api.handle(
                "POST", "/qa/ai", body={"question": "I have crushing chest pain and cannot breathe"}
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "emergency")
        generate.assert_not_called()

    def test_answer_cites_only_supplied_papers(self):
        plan = json.dumps({
            "language": "Hindi", "english_question": "Does garlic interact with warfarin?",
            "medicines": ["Garlic", "Warfarin"], "pubmed_query": "garlic warfarin",
            "in_scope": True, "possible_emergency": False,
        })
        answers = iter([
            (plan, "fake-model"),
            ("हाँ [PMID:555555]. गढ़ा हुआ [PMID:12345678].", "fake-model"),
        ])
        prompts = []

        def fake_generate(prompt, **kwargs):
            prompts.append(prompt)
            return next(answers)

        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test"}), \
                mock.patch.object(gemini, "generate", side_effect=fake_generate), \
                mock.patch.object(pubmed, "esearch", return_value=(1, ["555555"])), \
                mock.patch.object(pubmed, "efetch", side_effect=lambda ids, **_: [_paper(p) for p in ids]):
            status, body = api.handle("POST", "/qa/ai", body={"question": "क्या लहसुन वारफारिन के साथ असर करता है?"})

        self.assertEqual(status, 200, body)
        self.assertEqual(body["status"], "answered")
        self.assertIn("555555", body["cited_pmids"])
        self.assertEqual(body["removed_citations"], ["12345678"])
        self.assertNotIn("12345678", body["answer"])
        # The database's verified garlic-warfarin record was handed to the model.
        self.assertTrue(body["verified_records"])
        self.assertIn("Verified records from this database", prompts[1])
        for source in body["sources"] + body["other_sources"]:
            self.assertRegex(source["pubmed_url"], r"^https://pubmed\.ncbi\.nlm\.nih\.gov/\d+/$")
            self.assertNotIn("abstract", source)

    def test_no_sources_means_no_answer(self):
        plan = json.dumps({
            "language": "English", "english_question": "Does zzz cure qqq?", "medicines": [],
            "pubmed_query": "zzz qqq", "in_scope": True, "possible_emergency": False,
        })
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test"}), \
                mock.patch.object(gemini, "generate", return_value=(plan, "fake")) as generate, \
                mock.patch.object(pubmed, "esearch", return_value=(0, [])), \
                mock.patch.object(pubmed, "efetch", return_value=[]):
            status, body = api.handle("POST", "/qa/ai", body={"question": "Does zzz cure qqq?"})
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "no_sources")
        self.assertIsNone(body["answer"])
        self.assertEqual(generate.call_count, 1)  # the plan only; no answer was written


class NoKeyInRepositoryTests(unittest.TestCase):
    def test_no_google_api_key_is_committed(self):
        pattern = re.compile(r"AIza[0-9A-Za-z_\-]{30,}|AQ\.[0-9A-Za-z_\-]{30,}")
        for path in list((ROOT / "hdi").glob("*.py")) + list((ROOT / "web" / "src").rglob("*.ts*")):
            self.assertIsNone(pattern.search(path.read_text(encoding="utf-8")), str(path))


if __name__ == "__main__":
    unittest.main()
