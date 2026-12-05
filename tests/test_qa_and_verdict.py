"""Tests for the verdict block on pair checks and for the Q&A layer (POST /qa).

Both are checked against the real seeded database. The pairs used are chosen
by what the curated data says about them, looked up here, rather than by name,
so a re-curation that changes which pairs are documented does not break the
tests -- only a change in the guarantees does.
"""

import re
import shutil
import tempfile
import unittest
from pathlib import Path

from hdi import api, db, qa, seed, verdict

_TMPDIR = None
_DB = None


def setUpModule():
    global _TMPDIR, _DB
    _TMPDIR = tempfile.mkdtemp(prefix="hdi-qa-test-")
    _DB = Path(_TMPDIR) / "hdi.db"
    seed.build(db_path=_DB, verbose=False)


def tearDownModule():
    shutil.rmtree(_TMPDIR, ignore_errors=True)


def _pair_with(conn, status, evidence_verdict=None, ai=False):
    """Names of one stored pair with this status (and evidence verdict, if given).

    Human-decided pairs by default; ai=True picks one decided by AI verdicts.
    """
    sql = (
        "SELECT a.name AS a, b.name AS b FROM interactions i "
        "JOIN medicines a ON a.id = i.medicine_a_id "
        "JOIN medicines b ON b.id = i.medicine_b_id WHERE i.status = ? AND "
        + ("i.evidence_basis LIKE 'ai_%'" if ai else "(i.evidence_basis IS NULL OR i.evidence_basis NOT LIKE 'ai_%')")
    )
    params = [status]
    if evidence_verdict:
        sql += (
            " AND EXISTS (SELECT 1 FROM interaction_evidence e "
            "WHERE e.interaction_id = i.id AND e.verdict = ?)"
        )
        params.append(evidence_verdict)
    row = conn.execute(sql + " ORDER BY i.id LIMIT 1", params).fetchone()
    return (row["a"], row["b"]) if row else None


class VerdictBlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = db.connect(_DB)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def check(self, a, b):
        status, payload = api.handle(
            "GET", "/interactions/check", {"medicine_a": a, "medicine_b": b}, db_path=_DB
        )
        self.assertEqual(status, 200)
        return payload

    def test_confirmed_pair_cites_only_confirmed_pmids(self):
        a, b = _pair_with(self.conn, db.STATUS_INTERACTION_FOUND)
        payload = self.check(a, b)
        block = payload["verdict"]
        self.assertEqual(block["verdict"], verdict.VERDICT_CONFIRMED)
        self.assertEqual(block["confidence"], "human_verified")
        self.assertTrue(block["citations"])
        confirmed = {row["pmid"] for row in payload["evidence"] if row["verdict"] == "confirmed"}
        self.assertEqual(set(block["citations"]), confirmed)
        self.assertFalse(block["not_a_safety_claim"])

    def test_ai_confirmed_pair_is_labelled_ai_not_human(self):
        a, b = _pair_with(self.conn, db.STATUS_INTERACTION_FOUND, ai=True)
        payload = self.check(a, b)
        block = payload["verdict"]
        self.assertEqual(block["verdict"], verdict.VERDICT_CONFIRMED)
        self.assertEqual(block["confidence"], "ai_verified")
        self.assertIn("not reviewed by a human", block["confidence_label"])
        self.assertFalse(block["human_reviewed"])
        self.assertTrue(block["ai_reviewed"])
        self.assertEqual(block["citations_role"], "ai_confirmed")
        confirmed = {
            row["pmid"] for row in payload["evidence"]
            if row["verdict"] == "confirmed" and row["reviewed_by"] == "ai"
        }
        self.assertEqual(set(block["citations"]), confirmed)
        self.assertTrue(all(row["confidence"] != "human_verified" for row in payload["evidence"]))

    def test_no_documented_is_never_worded_as_safe(self):
        a, b = _pair_with(self.conn, db.STATUS_NO_DOCUMENTED_INTERACTION)
        block = self.check(a, b)["verdict"]
        self.assertEqual(block["verdict"], verdict.VERDICT_NOT_DOCUMENTED)
        self.assertTrue(block["not_a_safety_claim"])
        self.assertIn("not a safety claim", block["note"])
        self.assertNotRegex(block["label"].lower(), r"\bsafe\b")

    def test_curator_rejection_is_reported_as_such(self):
        pair = _pair_with(self.conn, db.STATUS_NO_DOCUMENTED_INTERACTION, "rejected")
        if pair is None:
            self.skipTest("no curator-rejected pair in the current curation")
        block = self.check(*pair)["verdict"]
        self.assertEqual(block["confidence"], "curator_rejected")
        self.assertTrue(block["human_reviewed"])
        self.assertTrue(block["citations"])

    def test_pair_outside_corpus_is_uncertain_with_no_citations(self):
        herbs = [r["name"] for r in self.conn.execute(
            "SELECT name FROM medicines WHERE medicine_type = 'herb' ORDER BY id LIMIT 2")]
        block = self.check(*herbs)["verdict"]
        self.assertEqual(block["verdict"], verdict.VERDICT_UNCERTAIN)
        self.assertEqual(block["confidence"], "not_in_corpus")
        self.assertEqual(block["citations"], [])

    def test_screened_sources_are_listed(self):
        a, b = _pair_with(self.conn, db.STATUS_NO_DOCUMENTED_INTERACTION)
        block = self.check(a, b)["verdict"]
        self.assertGreaterEqual(block["screened_count"], len(block["screened_pmids"]))
        for pmid in block["screened_pmids"]:
            self.assertRegex(pmid, r"^\d+$")

    def test_order_independent(self):
        a, b = _pair_with(self.conn, db.STATUS_INTERACTION_FOUND)
        self.assertEqual(self.check(a, b)["verdict"], self.check(b, a)["verdict"])


class QATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = db.connect(_DB)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def ask(self, question):
        status, payload = api.handle("POST", "/qa", body={"question": question}, db_path=_DB)
        self.assertEqual(status, 200, payload)
        return payload

    def test_pair_question_is_answered_from_the_record(self):
        a, b = _pair_with(self.conn, db.STATUS_INTERACTION_FOUND)
        payload = self.ask(f"Does {a.lower()} interact with {b.lower()}?")
        self.assertEqual(payload["status"], qa.STATUS_ANSWERED)
        (answer,) = payload["answers"]
        self.assertEqual(answer["kind"], "pair")
        self.assertTrue(answer["record_id"])
        self.assertTrue(answer["citations"])
        _, check = api.handle(
            "GET", "/interactions/check", {"medicine_a": a, "medicine_b": b}, db_path=_DB
        )
        self.assertEqual(answer["record_id"], check["id"])
        self.assertEqual(answer["verdict"], check["verdict"])

    def test_every_pmid_in_a_statement_is_cited(self):
        a, b = _pair_with(self.conn, db.STATUS_INTERACTION_FOUND)
        payload = self.ask(f"{a} with {b}")
        for answer in payload["answers"]:
            named = set(re.findall(r"\b\d{6,9}\b", answer["statement"]))
            cited = {c["pmid"] for c in answer["citations"]}
            self.assertLessEqual(named, cited | set(answer["verdict"]["screened_pmids"]))

    def test_quotes_are_stored_confirmed_sentences(self):
        a, b = _pair_with(self.conn, db.STATUS_INTERACTION_FOUND)
        (answer,) = self.ask(f"{a} and {b}")["answers"]
        stored = {
            row["evidence_sentence"]
            for row in self.conn.execute(
                "SELECT evidence_sentence FROM interaction_evidence "
                "WHERE interaction_id = ? AND verdict = 'confirmed'", (answer["record_id"],))
        }
        for quote in answer["quotes"]:
            self.assertIn(quote["sentence"], stored)

    def test_single_medicine_lists_only_documented_records(self):
        a, _ = _pair_with(self.conn, db.STATUS_INTERACTION_FOUND)
        (answer,) = self.ask(f"What interacts with {a}?")["answers"]
        self.assertEqual(answer["kind"], "medicine")
        for entry in answer["documented"]:
            self.assertTrue(entry["record_id"])
            self.assertEqual(entry["verdict"]["verdict"], verdict.VERDICT_CONFIRMED)

    def test_alias_is_recognised(self):
        row = self.conn.execute(
            "SELECT m.name, a.alias FROM medicine_aliases a JOIN medicines m ON m.id = a.medicine_id "
            "WHERE a.alias_type = 'synonym' AND length(a.normalized_alias) >= 5 ORDER BY 1 LIMIT 1"
        ).fetchone()
        payload = self.ask(f"what about {row['alias']}?")
        self.assertEqual([m["name"] for m in payload["recognised"]], [row["name"]])

    def test_question_with_no_medicine_is_declined_not_guessed(self):
        payload = self.ask("What is the weather like tomorrow?")
        self.assertEqual(payload["status"], qa.STATUS_NO_MEDICINE)
        self.assertEqual(payload["answers"], [])
        self.assertTrue(payload["note"])

    def test_recommendation_request_is_declined(self):
        payload = self.ask("What should I take for a headache?")
        self.assertTrue(payload["declined_recommendation"])
        self.assertIn("does not recommend", payload["declined_note"])

    def test_safety_question_is_declined_but_facts_returned(self):
        a, b = _pair_with(self.conn, db.STATUS_NO_DOCUMENTED_INTERACTION)
        payload = self.ask(f"Is it safe to take {a} with {b}?")
        self.assertTrue(payload["declined_recommendation"])
        (answer,) = payload["answers"]
        self.assertIn("not a safety claim", answer["statement"])
        self.assertNotRegex(answer["statement"].lower(), r"\bis safe\b")

    def test_red_flag_short_circuits(self):
        a, b = _pair_with(self.conn, db.STATUS_INTERACTION_FOUND)
        payload = self.ask(f"I have chest pain, can I take {a} with {b}?")
        self.assertEqual(payload["status"], qa.STATUS_EMERGENCY)
        self.assertEqual(payload["answers"], [])
        self.assertTrue(payload["actions"])

    def test_bad_requests(self):
        for body in ({}, {"question": ""}, {"question": 3}, {"question": "x" * 400},
                     {"question": "ok", "extra": 1}):
            status, payload = api.handle("POST", "/qa", body=body, db_path=_DB)
            self.assertEqual(status, 400, body)
        status, _ = api.handle("GET", "/qa", db_path=_DB)
        self.assertEqual(status, 405)

    def test_endpoint_is_listed(self):
        _, index = api.handle("GET", "/", db_path=_DB)
        self.assertIn("POST /qa", index["endpoints"])


if __name__ == "__main__":
    unittest.main()
