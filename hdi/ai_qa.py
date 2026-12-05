"""AI answers to free questions (English or Hindi), grounded in real PubMed papers.

`POST /qa/ai` takes a question in English, Hindi (Devanagari) or Hinglish and
answers it in the same language. The answer is written by Google Gemini, but
only from sources this module hands it, and every citation in it is checked:

  1. Red-flag screening (hdi.safety) runs first, on the question and on its
     English translation. A match returns the emergency response; no model
     writes anything.
  2. Gemini turns the question into an English question and a PubMed search
     (a planning step; it writes no answer text).
  3. Sources are gathered, never invented:
       * PubMed, searched live through NCBI E-utilities;
       * the stored research lists for any herb or drug from this database the
         question names (data/literature/literature.json);
       * this database's curator-verified interaction record for a named pair,
         and the PubMed papers it rests on.
  4. Gemini writes the answer from those sources alone, citing each claim as
     [PMID:<number>].
  5. Every PMID the answer cites is checked against the sources it was given.
     A citation to anything else is removed and reported in `removed_citations`.
     The sources list returned holds only real PubMed records, with title,
     authors, journal, year, DOI and links, as PubMed has them.

The model can still misread a paper, so the response says that the answer is
AI-written, and every claim can be checked against the linked abstract.
"""

import json
import urllib.parse
import re
from itertools import combinations

from hdi import gemini, literature, pubmed, safety
from hdi.interactions import check_pair
from hdi.qa import recognise

MAX_QUESTION_LENGTH = 500
MAX_LIVE_RESULTS = 8
MAX_STORED_PER_MEDICINE = 6
MAX_SOURCES = 18
MAX_ABSTRACT_CHARS = 1600
CACHE_SIZE = 200

DISCLAIMER = (
    "This answer was written by an AI model (Google Gemini) from the PubMed papers listed "
    "under it, and only those. It can still misread a paper, so check the abstract behind "
    "each citation. It is information, not medical advice: do not start, stop or change "
    "any medicine or herb without a doctor."
)

_PLAN_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "language": {"type": "STRING", "description": "Name of the language the user wrote in, e.g. English, Hindi, Hinglish"},
        "english_question": {"type": "STRING"},
        "medicines": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Herbs or drugs named, in English (common or botanical name)"},
        "pubmed_query": {"type": "STRING"},
        "in_scope": {"type": "BOOLEAN", "description": "True if this is a health, herb, drug, disease or medical-research question"},
        "possible_emergency": {"type": "BOOLEAN"},
    },
    "required": ["language", "english_question", "medicines", "pubmed_query", "in_scope", "possible_emergency"],
}

_PLAN_SYSTEM = (
    "You prepare literature searches for a medical research lookup tool about Ayurvedic "
    "herbs and conventional drugs. Given a user's question (English, Hindi in Devanagari, "
    "or Hinglish), return: the language it is written in; a faithful English translation; "
    "the herbs/drugs it names, in English (e.g. 'हल्दी' -> 'Turmeric', 'मेथी' -> 'Fenugreek', "
    "'गिलोय' -> 'Giloy'); a PubMed search query that would find peer-reviewed human studies, "
    "systematic reviews or meta-analyses answering it (use botanical names for herbs, e.g. "
    "Withania somnifera, Curcuma longa; use [tiab] tags; keep it short, at most three AND "
    "groups, no date filters); whether it is in scope (health, medicines, herbs, diseases, "
    "medical research); and whether the user describes a possible emergency happening now "
    "(chest pain, trouble breathing, stroke signs, suicidal thoughts, heavy bleeding, "
    "poisoning or overdose)."
)

_ANSWER_SYSTEM = """You are the research assistant of a herb-drug evidence database. You answer questions about Ayurvedic herbs, conventional drugs, diseases and their interactions using ONLY the numbered sources supplied in the prompt. These rules are absolute:

1. Every factual sentence must end with at least one citation in the exact form [PMID:12345678], using only PMIDs from the supplied sources. Never cite anything else, never invent a study, author, number or PMID, and never rely on outside knowledge for a claim.
2. Say what kind of study supports each point (meta-analysis, randomised trial, small trial, animal or lab study, review) and how strong or limited the evidence is. Never say a herb "cures" a disease; say what the studies found.
3. If the sources do not answer the question, or only partly, say so plainly. Do not fill the gap.
4. If the database's curator-verified interaction record is supplied, state its verdict first.
5. Do not prescribe: never mention any dose, amount, strength or frequency (not even ones used in a study; say "the dose studied" instead), never call anything "safe", and never advise starting, stopping or switching a medicine. End with one short sentence advising the user to consult a doctor before acting.
6. Write in the user's language: if the question is in Hindi, write natural Hindi in Devanagari; if Hinglish, write Hinglish in Roman script; otherwise English. Keep herb/drug names recognisable (you may add the English name in brackets). Keep PMID citations exactly as [PMID:number].
7. If the question is not about health, medicines, herbs or medical research, say politely that this tool only answers those, with no citations.
8. Be concise: a 1-2 sentence direct answer first, then up to 6 short bullet points ("- "), then the doctor sentence. Plain text with optional **bold**; no headings, no tables."""

_PMID_RE = re.compile(r"\[\s*PMID\s*:?\s*(\d{1,9})((?:\s*[,;]\s*(?:PMID\s*:?\s*)?\d{1,9})*)\s*\]", re.IGNORECASE)

_cache = {}


class AIRequestError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _validate(question):
    if not isinstance(question, str):
        raise AIRequestError("invalid_question", "`question` must be a string.")
    question = question.strip()
    if not question:
        raise AIRequestError("invalid_question", "`question` must not be empty.")
    if len(question) > MAX_QUESTION_LENGTH:
        raise AIRequestError(
            "invalid_question", f"`question` is longer than {MAX_QUESTION_LENGTH} characters."
        )
    return question


def _plan(question):
    text, model = gemini.generate(
        f"User question:\n{question}", system=_PLAN_SYSTEM, schema=_PLAN_SCHEMA, temperature=0.0,
        max_output_tokens=1024,
    )
    try:
        plan = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        plan = json.loads(match.group(0)) if match else {}
    plan.setdefault("english_question", question)
    plan.setdefault("medicines", [])
    plan.setdefault("pubmed_query", plan.get("english_question") or question)
    plan.setdefault("in_scope", True)
    plan.setdefault("possible_emergency", False)
    plan.setdefault("language", "English")
    return plan, model


def _emergency(question, matches, screen, language):
    actions = screen.emergency_actions(matches) if matches else [
        f"Call {screen.emergency_number['number']} now ({screen.emergency_number['label']}), "
        "or get to the nearest emergency department.",
        "Do not wait to look up herbs or medicines, and do not change any prescribed "
        "medicine on your own.",
    ]
    return {
        "status": "emergency",
        "question": question,
        "language": language,
        "message": (
            "What you described may be a medical emergency. This is not the place to "
            "look anything up right now."
        ),
        "red_flags": [
            {"category": m["category"], "label": m["label"], "message": m["message"]}
            for m in matches
        ],
        "actions": actions,
        "answer": None,
        "sources": [],
        "disclaimer": DISCLAIMER,
    }


def _source_from_paper(paper, origin):
    record = literature.citation(pubmed.for_storage(paper) if "mesh" in paper else paper)
    record["origin"] = origin
    return record


def _gather(conn, question, plan):
    """(sources by PMID in order, recognised medicines, verified records, notes)."""
    sources = {}
    notes = []

    def add(paper, origin):
        if paper and paper.get("pmid") and paper["pmid"] not in sources and len(sources) < MAX_SOURCES:
            sources[paper["pmid"]] = _source_from_paper(paper, origin)

    probe = " ".join([question, plan.get("english_question", ""), " ; ".join(plan.get("medicines", []))])
    recognised = recognise(conn, probe)[:3]

    # The database's own verified record for any named pair comes first.
    verified = []
    needed = []
    for left, right in combinations(recognised, 2):
        record, error = check_pair(conn, left["id"], right["id"])
        if error is not None:
            continue
        v = record.get("verdict") or {}
        verified.append({
            "medicine_a": record["medicine_a"]["name"],
            "medicine_b": record["medicine_b"]["name"],
            "record_id": record.get("id"),
            "verdict": v.get("verdict"),
            "label": v.get("label"),
            "evidence_level": v.get("evidence_level"),
            "confidence_label": v.get("confidence_label"),
            "note": v.get("note"),
            "interaction_type": record.get("interaction_type"),
            "severity": record.get("severity"),
            "description": record.get("description"),
            "pmids": list(v.get("citations") or []),
        })
        needed.extend(v.get("citations") or [])

    # Live PubMed search for the question itself.
    live_ids = []
    try:
        _count, live_ids = pubmed.esearch(plan["pubmed_query"], retmax=MAX_LIVE_RESULTS)
        if not live_ids and plan.get("english_question"):
            _count, live_ids = pubmed.esearch(plan["english_question"], retmax=MAX_LIVE_RESULTS)
    except pubmed.PubMedUnavailable:
        notes.append("PubMed could not be searched live just now; stored papers were used.")

    to_fetch = list(dict.fromkeys([str(p) for p in needed] + live_ids))
    fetched = {}
    if to_fetch:
        try:
            fetched = {p["pmid"]: p for p in pubmed.efetch(to_fetch)}
        except (pubmed.PubMedUnavailable, Exception):  # noqa: BLE001 -- fall back to stored papers
            notes.append("PubMed records could not be fetched live just now; stored papers were used.")

    for pmid in needed:
        add(fetched.get(str(pmid)) or literature.paper(pmid), "verified_interaction")
    for pmid in live_ids:
        add(fetched.get(pmid), "pubmed_search")

    for medicine in recognised:
        research = literature.research_for_medicine(medicine["id"], include_abstract=True)
        if not research:
            continue
        stored = research["meta_analyses"][:3] + research["clinical_trials"][:3]
        for paper in stored[:MAX_STORED_PER_MEDICINE]:
            add(paper, "stored_research")

    return list(sources.values()), recognised, verified, notes


def _prompt(question, plan, sources, verified, recognised):
    lines = [f"User question ({plan.get('language', 'unknown language')}): {question}"]
    if plan.get("english_question") and plan["english_question"] != question:
        lines.append(f"English translation: {plan['english_question']}")
    if verified:
        lines.append(
            "\nVerified records from this database (each says whether a human curator or "
            "the AI reviewer verified it; when it says AI-verified, tell the user no human "
            "has reviewed that record):"
        )
        for rec in verified:
            cites = ", ".join(f"PMID:{p}" for p in rec["pmids"]) or "no PMIDs"
            lines.append(
                f"- {rec['medicine_a']} + {rec['medicine_b']}: verdict '{rec['label'] or rec['verdict']}'"
                f" ({rec['confidence_label'] or 'n/a'}; evidence level {rec['evidence_level'] or 'n/a'}); "
                f"rests on {cites}. Type: {rec['interaction_type'] or 'n/a'}; severity: "
                f"{rec['severity'] or 'n/a'}. {rec['description'] or rec['note'] or ''}"
            )
    for medicine in recognised:
        research = literature.research_for_medicine(medicine["id"])
        if research and research["conditions_studied"]:
            top = ", ".join(
                f"{c['name']} ({c['paper_count']})" for c in research["conditions_studied"][:10]
            )
            lines.append(
                f"\nConditions {medicine['name']} has been studied for in human clinical papers "
                f"(MeSH indexing, paper counts; only cite a PMID from the sources below): {top}"
            )
    lines.append(
        "\nSources. Cite them only by their PubMed ID, exactly as written after 'PMID:' "
        "(for example [PMID:" + (sources[0]["pmid"] if sources else "12345678") + "]):"
    )
    for src in sources:
        types = ", ".join(t for t in src.get("publication_types", []) if t != "Journal Article")
        abstract = (src.get("abstract") or src.get("conclusion") or "(no abstract)")[:MAX_ABSTRACT_CHARS]
        lines.append(
            f"\n--- PMID:{src['pmid']} | {src['title']} | {src.get('journal_abbrev') or src.get('journal')}, "
            f"{src.get('year') or 'n.d.'} | {types or 'Journal Article'}\nAbstract: {abstract}"
        )
    return "\n".join(lines)


def _check_citations(text, allowed):
    """Keep citations to supplied sources; strip and report any other."""
    cited, removed = [], []

    def fix(match):
        numbers = [match.group(1)] + re.findall(r"\d{1,9}", match.group(2) or "")
        kept = []
        for number in numbers:
            if number in allowed:
                kept.append(number)
                if number not in cited:
                    cited.append(number)
            elif number not in removed:
                removed.append(number)
        return "".join(f"[PMID:{n}]" for n in kept)

    cleaned = _PMID_RE.sub(fix, text)
    # A bare "PMID 123" outside brackets that is not a source is also removed.
    def bare(match):
        number = match.group(1)
        if number in allowed:
            if number not in cited:
                cited.append(number)
            return f"[PMID:{number}]"
        if number not in removed:
            removed.append(number)
        return ""
    cleaned = re.sub(r"(?<!\[)\bPMID\s*:?\s*(\d{4,9})\b(?!\])", bare, cleaned)
    cleaned = re.sub(r"[ \t]+([.,;])", r"\1", cleaned)
    return cleaned.strip(), cited, removed


def answer(conn, question, red_flags_path=None):
    question = _validate(question)
    key = re.sub(r"\s+", " ", question.lower())
    if key in _cache:
        return _cache[key]

    screen = safety.load_red_flags(red_flags_path)
    matches = screen.check(question)
    if matches:
        return _emergency(question, matches, screen, None)

    if not gemini.is_configured():
        raise AIRequestError(
            "ai_unavailable", "The AI answer service is not configured on this server (GEMINI_API_KEY)."
        )

    try:
        plan, plan_model = _plan(question)
    except gemini.GeminiUnavailable as exc:
        raise AIRequestError("ai_unavailable", f"The AI model is busy or unavailable. {exc}") from exc

    matches = screen.check(plan.get("english_question", ""))
    if matches or plan.get("possible_emergency"):
        return _emergency(question, matches, screen, plan.get("language"))

    if not plan.get("in_scope", True):
        result = {
            "status": "out_of_scope",
            "question": question,
            "language": plan.get("language"),
            "english_question": plan.get("english_question"),
            "answer": (
                "यह टूल केवल जड़ी-बूटियों, दवाओं, बीमारियों और चिकित्सा शोध से जुड़े सवालों के जवाब देता है।"
                if (plan.get("language") or "").lower().startswith("hindi")
                else "This tool only answers questions about herbs, medicines, diseases and medical research."
            ),
            "sources": [],
            "cited_pmids": [],
            "removed_citations": [],
            "recognised": [],
            "verified_records": [],
            "pubmed_query": None,
            "model": plan_model,
            "notes": [],
            "disclaimer": DISCLAIMER,
        }
        return result

    sources, recognised, verified, notes = _gather(conn, question, plan)
    if not sources:
        return {
            "status": "no_sources",
            "question": question,
            "language": plan.get("language"),
            "english_question": plan.get("english_question"),
            "answer": None,
            "message": (
                "No PubMed paper could be found for this question, so no answer is given "
                "rather than a guess. Try naming the herb or drug and the condition."
            ),
            "sources": [],
            "cited_pmids": [],
            "removed_citations": [],
            "recognised": recognised,
            "verified_records": verified,
            "pubmed_query": plan.get("pubmed_query"),
            "model": plan_model,
            "notes": notes,
            "disclaimer": DISCLAIMER,
        }

    prompt = _prompt(question, plan, sources, verified, recognised)
    try:
        text, model = gemini.generate(
            prompt,
            system=_ANSWER_SYSTEM, temperature=0.2, max_output_tokens=4096,
        )
    except gemini.GeminiUnavailable as exc:
        raise AIRequestError("ai_unavailable", f"The AI model is busy or unavailable. {exc}") from exc

    allowed = {s["pmid"] for s in sources}
    cleaned, cited, removed = _check_citations(text, allowed)
    if not cited and removed:
        # The model cited something, but nothing it was given (often list
        # positions instead of PMIDs). Ask once more, pointing at the mistake.
        try:
            retry, model = gemini.generate(
                prompt + "\n\nIMPORTANT: your previous answer cited "
                + ", ".join(removed[:5])
                + ", which are not PMIDs of the sources above. Cite only the 7-8 digit PMIDs listed.",
                system=_ANSWER_SYSTEM, temperature=0.1, max_output_tokens=4096,
            )
            cleaned, cited, removed = _check_citations(retry, allowed)
        except gemini.GeminiUnavailable:
            pass
    by_pmid = {s["pmid"]: s for s in sources}
    cited_sources = [by_pmid[p] for p in cited]
    other_sources = [s for s in sources if s["pmid"] not in set(cited)]
    for src in cited_sources + other_sources:
        src.pop("abstract", None)

    result = {
        "status": "answered" if cited else "answered_without_citation",
        "question": question,
        "language": plan.get("language"),
        "english_question": plan.get("english_question"),
        "answer": cleaned,
        "sources": cited_sources,
        "other_sources": other_sources,
        "cited_pmids": cited,
        "removed_citations": removed,
        "recognised": recognised,
        "verified_records": verified,
        "pubmed_query": plan.get("pubmed_query"),
        "pubmed_search_url": "https://pubmed.ncbi.nlm.nih.gov/?term="
        + urllib.parse.quote(plan.get("pubmed_query") or ""),
        "model": model,
        "notes": notes,
        "disclaimer": DISCLAIMER,
    }
    if len(_cache) >= CACHE_SIZE:
        _cache.pop(next(iter(_cache)))
    _cache[key] = result
    return result
