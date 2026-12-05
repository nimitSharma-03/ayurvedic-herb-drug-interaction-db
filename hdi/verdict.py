"""The verdict block: one plain answer for a pair, with its confidence and its sources.

Every pair check carries a `verdict` object built here. It restates, in the three
words the project is presented with, what the stored record already says:

  confirmed       a curator confirmed at least one sentence describing an
                  interaction for this pair (status interaction_found)
  not_documented  the pair's abstracts were searched or reviewed and nothing was
                  confirmed (status no_documented_interaction) -- never "safe"
  uncertain       there is no adequate basis to answer: the curator marked the
                  evidence unclear, or no evidence was collected for the pair
                  (status insufficient_evidence)

It adds nothing that is not in the record. Its job is to make three things that
were already true in the backend impossible to miss on screen:

  1. the verdict itself,
  2. how much confidence the record carries and who gave it (a human curator,
     a language model -- labelled AI-verified, never human-verified -- or
     nobody), and
  3. the sources: the PMIDs behind the verdict, plus the PMIDs that were
     harvested and screened for the pair, so a "not documented" answer still
     shows where the search looked.

hdi.extract only proposes candidate sentences. A human-verified "confirmed"
exists only where a person recorded one in data/processed/curation_sheet.csv.
Candidates no person reviewed (those from herbs and drugs added later) were
judged by Google Gemini (hdi.ai_curate, data/processed/ai_curation.csv); those
records carry the ai_* confidences and human_reviewed false.
"""

import json

from hdi import db

ABSTRACTS_PATH = db.ROOT / "data" / "raw" / "raw_abstracts.json"

# How many screened PMIDs to list in full. The count is always exact; the list
# is capped so a pair with a long search result does not bloat every response.
SCREENED_LIST_LIMIT = 25

VERDICT_CONFIRMED = "confirmed"
VERDICT_NOT_DOCUMENTED = "not_documented"
VERDICT_UNCERTAIN = "uncertain"

LABELS = {
    VERDICT_CONFIRMED: "Confirmed interaction",
    VERDICT_NOT_DOCUMENTED: "No documented interaction",
    VERDICT_UNCERTAIN: "Uncertain",
}

CONFIDENCE_LABELS = {
    "human_verified": "Human-verified by a curator",
    "ai_verified": "AI-verified (Gemini), not reviewed by a human",
    "ai_rejected": "AI reviewed (Gemini) and rejected the candidate evidence; no human review",
    "ai_unclear": "AI reviewed (Gemini); evidence unclear; no human review",
    "curator_rejected": "Curator reviewed and rejected the candidate evidence",
    "curator_unclear": "Curator reviewed; evidence unclear",
    "searched_no_finding": "Searched; no interaction language found",
    "no_abstracts": "Searched; PubMed returned no abstracts",
    "not_in_corpus": "Outside the searched corpus; no evidence collected",
}

NOT_SAFETY_NOTES = {
    "not_documented": "A search with no finding. This is not a safety claim.",
    "uncertain": "There is no adequate basis to answer either way. This is not a safety claim.",
}

_screened_cache = {}


def _screened_index(path=ABSTRACTS_PATH):
    """(herb, drug) -> sorted distinct PMIDs harvested for that pair.

    Cached against the file's size and mtime, like hdi.stats, because the
    corpus is a few megabytes and every pair check would otherwise re-read it.
    An absent file yields an empty index: the verdict still has its citations,
    it just cannot list what else was screened.
    """
    try:
        stat = path.stat()
    except OSError:
        return {}
    key = (str(path), stat.st_size, stat.st_mtime_ns)
    cached = _screened_cache.get("index")
    if cached is not None and cached[0] == key:
        return cached[1]
    with open(path, encoding="utf-8") as handle:
        records = json.load(handle)
    index = {}
    for record in records:
        pair = (record["herb_name"].lower(), record["drug_name"].lower())
        index.setdefault(pair, set()).add(str(record["pmid"]))
    index = {pair: sorted(pmids) for pair, pmids in index.items()}
    _screened_cache["index"] = (key, index)
    return index


def screened_pmids(medicine_a, medicine_b):
    """PMIDs harvested for this pair, whichever side is the herb."""
    index = _screened_index()
    a, b = medicine_a["name"].lower(), medicine_b["name"].lower()
    return index.get((a, b)) or index.get((b, a)) or []


def _distinct(values):
    seen, ordered = set(), []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            ordered.append(value)
    return ordered


def _confidence(record):
    status = record["status"]
    basis = record.get("evidence_basis") or ""
    verdicts = {row.get("verdict") for row in record.get("evidence", [])}
    if basis.startswith("ai_"):
        # The record rests on AI verdicts only (hdi.ai_curate); say so.
        if status == db.STATUS_INTERACTION_FOUND:
            return "ai_verified"
        if status == db.STATUS_NO_DOCUMENTED_INTERACTION:
            return "ai_rejected"
        return "ai_unclear"
    if status == db.STATUS_INTERACTION_FOUND:
        return "human_verified"
    if status == db.STATUS_NO_DOCUMENTED_INTERACTION:
        if "rejected" in verdicts or "rejected" in basis:
            return "curator_rejected"
        if "no_abstracts" in basis:
            return "no_abstracts"
        return "searched_no_finding"
    # insufficient_evidence
    if "unclear" in verdicts or "unclear" in basis:
        return "curator_unclear"
    return "not_in_corpus"


def build(record):
    """The verdict block for one interaction record (the public projection)."""
    status = record["status"]
    if status == db.STATUS_INTERACTION_FOUND:
        verdict = VERDICT_CONFIRMED
    elif status == db.STATUS_NO_DOCUMENTED_INTERACTION:
        verdict = VERDICT_NOT_DOCUMENTED
    else:
        verdict = VERDICT_UNCERTAIN

    evidence = record.get("evidence", [])
    confidence = _confidence(record)
    by_ai = confidence.startswith("ai_")
    # Cite only the verdicts the record rests on: the human ones, or (for a
    # record decided by AI) the AI ones.
    deciding = [row for row in evidence if (row.get("reviewed_by") == "ai") == by_ai] or evidence
    confirmed = [row["pmid"] for row in deciding if row.get("verdict") == "confirmed"]
    reviewed = [row["pmid"] for row in deciding]
    citations = _distinct(confirmed) if verdict == VERDICT_CONFIRMED else _distinct(reviewed)

    screened = screened_pmids(record["medicine_a"], record["medicine_b"])

    return {
        "verdict": verdict,
        "label": LABELS[verdict],
        "confidence": confidence,
        "confidence_label": CONFIDENCE_LABELS[confidence],
        "evidence_level": record.get("evidence_level"),
        # The PMIDs the verdict rests on: the curator-confirmed ones for a
        # confirmed pair, otherwise every PMID a curator reviewed for it.
        "citations": citations,
        "citations_role": (
            ("ai_confirmed" if by_ai else "curator_confirmed")
            if verdict == VERDICT_CONFIRMED
            else ("ai_reviewed" if by_ai else "curator_reviewed")
        ),
        "screened_count": len(screened),
        "screened_pmids": screened[:SCREENED_LIST_LIMIT],
        "human_reviewed": confidence.startswith("curator_") or confidence == "human_verified",
        "ai_reviewed": by_ai,
        "not_a_safety_claim": verdict != VERDICT_CONFIRMED,
        "note": NOT_SAFETY_NOTES.get(verdict),
    }
