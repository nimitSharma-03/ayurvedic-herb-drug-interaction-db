"""The Q&A layer (Objective 7): questions answered only from stored, cited records.

`POST /qa` takes a question in plain words -- "does garlic interact with
warfarin?", "what interacts with metformin?" -- and answers it by looking up the
records this database already holds. It is a convenience layer over the pair
check, not a separate source of knowledge:

  * No generative model is used. Medicine names are recognised by matching the
    question against the names and aliases in the reference tables, and every
    sentence in an answer is filled in from a stored record.
  * Every answer carries the `record_id` it was built from, the verdict block
    (hdi.verdict) and the PMIDs behind it. An answer without a record does not
    exist: a question no record can answer gets `no_medicine_recognised` and an
    explanation, never a guess.
  * It never recommends. A question that asks what to take, what is best, or
    what to replace something with is flagged `declined_recommendation`, the
    recommendation part is declined in so many words, and only the interaction
    facts for any medicines it names are returned.
  * Red-flag text (hdi.safety) short-circuits to the same emergency response as
    /recommend, before any lookup.
"""

import re
from itertools import combinations

from hdi import db, safety, verdict
from hdi.catalog import medicine_summary
from hdi.interactions import DISCLAIMER, check_pair, interaction_counts, interactions_for_medicine
from hdi.normalize import normalize_name

MAX_QUESTION_LENGTH = 300
MAX_MEDICINES = 4
MAX_DOCUMENTED_LISTED = 10
MAX_QUOTES_PER_ANSWER = 2
MIN_ALIAS_LENGTH = 4

STATUS_ANSWERED = "answered"
STATUS_NO_MEDICINE = "no_medicine_recognised"
STATUS_EMERGENCY = "emergency"

# Wording that asks the tool to choose a treatment. Matched on the normalized
# question, so punctuation and case do not matter.
_RECOMMENDATION_RE = re.compile(
    r"\b(recommend\w*|suggest\w*|prescri\w*|best|instead of|replace\w*|substitut\w*|"
    r"alternative\w*|cure\w*|good for|helps? with|should i (take|use|start|stop)|"
    r"what (should|can|could) i (take|use)|which (herb|medicine|drug|tablet)s?|"
    r"is it (ok|okay|safe|fine)|safe to|can i (take|use|have)|"
    r"how much|dose|dosage)\b"
)

DECLINED_NOTE = (
    "This tool does not recommend what to take, what to stop, or how much, and it "
    "does not say whether a combination is safe. It only "
    "reports whether a specific herb and a specific drug have a documented interaction "
    "in curated PubMed literature, with the source shown. Ask a qualified clinician "
    "about treatment."
)

NO_MEDICINE_NOTE = (
    "No herb or drug from this database was recognised in the question. The Q&A layer "
    "can only answer from stored, cited records about the herbs and drugs in the "
    "reference tables, so it does not answer anything else."
)

TRACEABILITY_NOTE = (
    "Every statement above was filled in from a stored record, named by its record_id, "
    "and lists the PubMed IDs it rests on. No generative model writes any part of an "
    "answer, and a question that no record covers is declined rather than guessed."
)


class QARequestError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _validate(question):
    if question is None or not isinstance(question, str):
        raise QARequestError("invalid_question", "`question` must be a string.")
    question = question.strip()
    if not question:
        raise QARequestError("invalid_question", "`question` must not be empty.")
    if len(question) > MAX_QUESTION_LENGTH:
        raise QARequestError(
            "invalid_question",
            f"`question` is longer than {MAX_QUESTION_LENGTH} characters.",
        )
    return question


def _terms(conn):
    """Every recognisable (normalized term, medicine id), longest first.

    Brand names are used for matching only, as in the rest of the API: the
    answer names the medicine, never the product.
    """
    terms = {}
    for row in conn.execute("SELECT id, normalized_name FROM medicines"):
        terms.setdefault(row["normalized_name"], row["id"])
    for row in conn.execute("SELECT medicine_id, normalized_alias FROM medicine_aliases"):
        if len(row["normalized_alias"]) >= MIN_ALIAS_LENGTH:
            terms.setdefault(row["normalized_alias"], row["medicine_id"])
    return sorted(terms.items(), key=lambda item: (-len(item[0]), item[0]))


def recognise(conn, question):
    """Medicines named in the question, in the order they appear.

    Longest terms are matched first and claim their span, so "indian ginseng"
    is not also read as something shorter inside it. Matching is on whole words
    of the normalized text.
    """
    text = f" {normalize_name(question)} "
    taken = [False] * len(text)
    found = {}
    for term, medicine_id in _terms(conn):
        needle = f" {term} "
        start = text.find(needle)
        while start != -1:
            span = range(start + 1, start + 1 + len(term))
            if not any(taken[i] for i in span):
                for i in span:
                    taken[i] = True
                if medicine_id not in found:
                    found[medicine_id] = (start, term)
            start = text.find(needle, start + 1)
    ordered = sorted(found.items(), key=lambda item: item[1][0])
    results = []
    for medicine_id, (_pos, term) in ordered:
        summary = medicine_summary(conn, medicine_id)
        results.append({**summary, "matched_text": term})
    return results


def _citations(pmids):
    return [{"pmid": pmid, "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"} for pmid in pmids]


def _quotes(record):
    """Up to two confirmed sentences the verdict rests on, quoted as stored, with their PMID.

    For a pair decided by the AI reviewer those are its AI-confirmed sentences,
    and the verdict block (ai_reviewed) says so.
    """
    by_ai = bool(record.get("verdict", {}).get("ai_reviewed"))
    quotes, seen = [], set()
    for row in record.get("evidence", []):
        if (row.get("reviewed_by") == "ai") != by_ai:
            continue
        if row.get("verdict") != "confirmed" or row["pmid"] in seen:
            continue
        seen.add(row["pmid"])
        quotes.append({"pmid": row["pmid"], "sentence": row["evidence_sentence"]})
        if len(quotes) == MAX_QUOTES_PER_ANSWER:
            break
    return quotes


def _pair_statement(record):
    block = record["verdict"]
    a, b = record["medicine_a"]["name"], record["medicine_b"]["name"]
    parts = [f"{a} and {b}: {block['label'].lower()}.", record["description"]]
    if block["verdict"] != verdict.VERDICT_CONFIRMED:
        if block["screened_count"] and "screened" not in (record["description"] or ""):
            parts.append(
                f"{block['screened_count']} PubMed abstract(s) were harvested and screened for this pair."
            )
        parts.append(block["note"])
    return " ".join(part for part in parts if part)


def _pair_answer(record):
    block = record["verdict"]
    return {
        "kind": "pair",
        "record_id": record["id"],
        "medicine_a": record["medicine_a"],
        "medicine_b": record["medicine_b"],
        "status": record["status"],
        "verdict": block,
        "statement": _pair_statement(record),
        "citations": _citations(block["citations"]),
        "quotes": _quotes(record),
    }


def _medicine_answer(conn, medicine):
    documented = interactions_for_medicine(
        conn, medicine["id"], status=db.STATUS_INTERACTION_FOUND, include_evidence=True
    )
    counts = interaction_counts(conn, medicine["id"])
    listed = []
    for record in documented[:MAX_DOCUMENTED_LISTED]:
        other = record["medicine_b"]
        listed.append(
            {
                "record_id": record["id"],
                "other": other,
                "verdict": record["verdict"],
                "citations": _citations(record["verdict"]["citations"]),
            }
        )

    found = counts.get(db.STATUS_INTERACTION_FOUND, 0)
    none_found = counts.get(db.STATUS_NO_DOCUMENTED_INTERACTION, 0)
    unclear = counts.get(db.STATUS_INSUFFICIENT_EVIDENCE, 0)
    if found:
        names = ", ".join(
            entry["other"]["name"] + (" (AI-verified, not human-reviewed)"
                                      if entry["verdict"].get("ai_reviewed") else "")
            for entry in listed
        )
        by_ai = sum(1 for record in documented if record["verdict"].get("ai_reviewed"))
        statement = (
            f"{medicine['name']} has {found} documented interaction(s) in this database"
            + (f" ({found - by_ai} curator-confirmed, {by_ai} AI-verified)" if by_ai else
               ", each curator-confirmed")
            + f": {names}."
        )
    else:
        statement = (
            f"{medicine['name']} has no curator-confirmed documented interaction in this "
            f"database."
        )
    statement += (
        f" {none_found} other searched pair(s) have no documented interaction and "
        f"{unclear} are uncertain; neither is a safety claim. Check a specific pair to "
        f"see its sources."
    )
    return {
        "kind": "medicine",
        "record_id": None,
        "medicine": {key: medicine[key] for key in medicine if key != "matched_text"},
        "statement": statement,
        "counts": {
            db.STATUS_INTERACTION_FOUND: found,
            db.STATUS_NO_DOCUMENTED_INTERACTION: none_found,
            db.STATUS_INSUFFICIENT_EVIDENCE: unclear,
        },
        "documented": listed,
        "citations": _citations(
            sorted({pmid for entry in listed for pmid in entry["verdict"]["citations"]})
        ),
    }


def _emergency(question, matches, screen):
    return {
        "status": STATUS_EMERGENCY,
        "question": question,
        "message": (
            "What you described may be a medical emergency. This is not the place to "
            "look anything up right now."
        ),
        "red_flags": [
            {"category": m["category"], "label": m["label"], "message": m["message"]}
            for m in matches
        ],
        "actions": screen.emergency_actions(matches),
        "recognised": [],
        "declined_recommendation": False,
        "declined_note": None,
        "answers": [],
        "traceability_note": TRACEABILITY_NOTE,
        "disclaimer": DISCLAIMER,
    }


def answer(conn, question, red_flags_path=None):
    """Answer one question from stored records. Raises QARequestError on bad input."""
    question = _validate(question)

    screen = safety.load_red_flags(red_flags_path)
    matches = screen.check(question)
    if matches:
        return _emergency(question, matches, screen)

    declined = bool(_RECOMMENDATION_RE.search(normalize_name(question)))
    recognised = recognise(conn, question)[:MAX_MEDICINES]

    response = {
        "status": STATUS_ANSWERED if recognised else STATUS_NO_MEDICINE,
        "question": question,
        "recognised": recognised,
        "declined_recommendation": declined,
        "declined_note": DECLINED_NOTE if declined else None,
        "answers": [],
        "note": None if recognised else NO_MEDICINE_NOTE,
        "traceability_note": TRACEABILITY_NOTE,
        "method": (
            "Names and aliases matched against the reference tables; answers filled in "
            "from stored interaction records. No generative model."
        ),
        "disclaimer": DISCLAIMER,
    }

    if len(recognised) == 1:
        response["answers"].append(_medicine_answer(conn, recognised[0]))
    else:
        for left, right in combinations(recognised, 2):
            record, error = check_pair(conn, left["id"], right["id"])
            if error is None:
                response["answers"].append(_pair_answer(record))

    # Every answer must be traceable: a pair answer names its record (or, for a
    # pair outside the corpus, says it has none and why), a medicine answer lists
    # the records it summarises. Anything else is a bug, not an answer.
    for item in response["answers"]:
        if item["kind"] == "pair":
            assert item["verdict"] is not None
        else:
            assert all(entry["record_id"] for entry in item["documented"])

    return response
