"""AI review of candidate interaction sentences, kept apart from human curation.

    python -m hdi.ai_curate review      # Gemini verdicts for candidates no human has reviewed
    python -m hdi.ai_curate agreement   # Gemini, blind, on the human-reviewed rows: how often it agrees

Why this exists. data/processed/curation_sheet.csv holds verdicts that a person
recorded, row by row. When the corpus grew past those rows (new herbs and drugs
added later), the new candidate sentences were reviewed by a language model
instead. Those verdicts are written to a different file,
data/processed/ai_curation.csv, and everything downstream labels them as
AI-verified: the evidence rows carry confidence "ai_verified" or "ai_reviewed",
never "human_verified", and the verdict block says "AI-verified (Gemini), not
reviewed by a human". Nothing in this module writes to the human sheet.

How far to trust an AI verdict is measured, not asserted: `agreement` gives the
model the same rows the human curator reviewed, without the human verdicts, and
records how often the two agree (data/processed/ai_agreement.json). That number
is shown on the How-it-works page next to every AI-verified record.

The model sees exactly what a curator sees: the pair, the trigger phrase and
group, the negation flag and the evidence sentence -- plus the abstract's title
for context. Its answers are cached in the output file, so re-running does not
call it again for a row it has already judged.
"""

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path

from hdi import gemini

ROOT = Path(__file__).resolve().parent.parent
CANDIDATES_JSON = ROOT / "data" / "processed" / "candidates.json"
HUMAN_SHEET_CSV = ROOT / "data" / "processed" / "curation_sheet.csv"
AI_SHEET_CSV = ROOT / "data" / "processed" / "ai_curation.csv"
AGREEMENT_JSON = ROOT / "data" / "processed" / "ai_agreement.json"
AGREEMENT_ROWS_CSV = ROOT / "data" / "processed" / "ai_agreement_rows.csv"
RAW_ABSTRACTS_JSON = ROOT / "data" / "raw" / "raw_abstracts.json"

VERDICTS = ("confirmed", "rejected", "unclear")
REVIEWER = "ai:gemini"

FIELDNAMES = [
    "herb", "drug", "drug_class", "source_pmid", "trigger_matched", "trigger_group",
    "negated", "confidence", "priority_tier", "evidence_sentence", "verdict",
    "notes", "reviewer", "ai_model", "reviewed_at",
]

SYSTEM = (
    "You are a careful pharmacology curator reviewing sentences that an automatic "
    "extractor pulled from PubMed abstracts as possible herb-drug interaction evidence. "
    "Follow the project's curation rules exactly:\n"
    "- confirmed: the sentence (with the neighbouring sentence it was found in) describes "
    "a real interaction between THIS herb and THIS drug -- a change in the drug's effect, "
    "level, toxicity or risk when the two are combined, or an explicit warning about "
    "combining them. A study where the herb was given together with the drug and changed "
    "its effect counts. An animal or in-vitro finding counts if it is explicitly about the "
    "combination.\n"
    "- rejected: it does not describe an interaction between them: the two are only "
    "mentioned in the same text, the drug is merely a comparator or positive control "
    "(e.g. 'compared with metformin'), the sentence is about something else, or the "
    "sentence states that NO interaction was found.\n"
    "- unclear: it might describe an interaction but is too ambiguous to call without "
    "the full article.\n"
    "Judge only from the text given. Do not use outside knowledge to confirm an "
    "interaction the text does not state."
)

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "verdict": {"type": "STRING", "enum": list(VERDICTS)},
        "reason": {"type": "STRING"},
    },
    "required": ["verdict", "reason"],
}


def row_key(row):
    return (
        row["herb"], row["drug"], str(row["source_pmid"]), row["trigger_matched"],
        row["evidence_sentence"].strip(),
    )


def read_csv(path):
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def titles():
    if not RAW_ABSTRACTS_JSON.exists():
        return {}
    records = json.loads(RAW_ABSTRACTS_JSON.read_text(encoding="utf-8"))
    return {str(r["pmid"]): r.get("title") or "" for r in records}


def judge(row, title):
    """(verdict, reason, model) for one candidate row. Raises GeminiUnavailable."""
    negated = str(row.get("negated")).strip().lower() == "true"
    prompt = (
        f"Herb: {row['herb']}\n"
        f"Drug: {row['drug']}\n"
        f"Paper title (PMID {row['source_pmid']}): {title or '(not available)'}\n"
        f"Trigger phrase the extractor matched: {row['trigger_matched']!r} "
        f"(group: {row['trigger_group']})\n"
        f"Extractor's negation flag: {'the trigger looks negated' if negated else 'not negated'}\n"
        f"Evidence sentence(s):\n\"\"\"{row['evidence_sentence']}\"\"\"\n\n"
        "Return the verdict (confirmed, rejected or unclear) and a one-sentence reason."
    )
    text, model = gemini.generate(
        prompt, system=SYSTEM, schema=SCHEMA, temperature=0.0, max_output_tokens=512, thinking="low",
    )
    data = json.loads(text)
    verdict = (data.get("verdict") or "").strip().lower()
    if verdict not in VERDICTS:
        verdict = "unclear"
    return verdict, (data.get("reason") or "").strip(), model


def _drug_class(drug):
    from hdi.curate import DRUG_CLASSES

    return DRUG_CLASSES.get(drug, "")


def review(limit=None):
    """Gemini verdicts for every candidate that has no human verdict."""
    from hdi.curate import priority_tier

    candidates = json.loads(CANDIDATES_JSON.read_text(encoding="utf-8"))
    human = {row_key(r) for r in read_csv(HUMAN_SHEET_CSV)}
    done = {row_key(r): r for r in read_csv(AI_SHEET_CSV)}
    title_of = titles()

    pending = [c for c in candidates if row_key(c) not in human]
    out, called = [], 0
    for candidate in pending:
        key = row_key(candidate)
        if key in done and done[key].get("verdict") in VERDICTS:
            out.append(done[key])
            continue
        if limit is not None and called >= limit:
            continue
        row = {
            "herb": candidate["herb"],
            "drug": candidate["drug"],
            "drug_class": _drug_class(candidate["drug"]),
            "source_pmid": str(candidate["source_pmid"]),
            "trigger_matched": candidate["trigger_matched"],
            "trigger_group": candidate["trigger_group"],
            "negated": str(bool(candidate["negated"])),
            "confidence": "auto_extracted",
            "priority_tier": priority_tier(candidate),
            "evidence_sentence": candidate["evidence_sentence"],
        }
        verdict, reason, model = judge(row, title_of.get(row["source_pmid"]))
        called += 1
        row.update({
            "verdict": verdict,
            "notes": reason,
            "reviewer": REVIEWER,
            "ai_model": model,
            "reviewed_at": dt.date.today().isoformat(),
        })
        out.append(row)
        print(f"  {row['herb']} + {row['drug']} PMID {row['source_pmid']}: {verdict}", flush=True)

    out.sort(key=lambda r: (r["herb"], r["drug"], int(r["source_pmid"])))
    with open(AI_SHEET_CSV, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES, lineterminator="\n")
        writer.writeheader()
        for row in out:
            writer.writerow({k: row.get(k, "") for k in FIELDNAMES})
    return out, called


def cohen_kappa(pairs, labels=VERDICTS):
    n = len(pairs)
    if not n:
        return None
    observed = sum(1 for a, b in pairs if a == b) / n
    expected = sum(
        (sum(1 for a, _ in pairs if a == label) / n) * (sum(1 for _, b in pairs if b == label) / n)
        for label in labels
    )
    if expected == 1:
        return 1.0
    return (observed - expected) / (1 - expected)


def agreement():
    """Gemini, without the human verdicts, on every human-reviewed row."""
    human_rows = [r for r in read_csv(HUMAN_SHEET_CSV) if (r.get("verdict") or "").strip() in VERDICTS]
    cached = {row_key(r): r for r in read_csv(AGREEMENT_ROWS_CSV)}
    title_of = titles()
    rows, model_used = [], None
    for row in human_rows:
        key = row_key(row)
        if key in cached and cached[key].get("ai_verdict") in VERDICTS:
            ai_verdict, reason, model = cached[key]["ai_verdict"], cached[key]["ai_reason"], cached[key]["ai_model"]
        else:
            ai_verdict, reason, model = judge(row, title_of.get(str(row["source_pmid"])))
            print(f"  {row['herb']} + {row['drug']}: human={row['verdict']} ai={ai_verdict}", flush=True)
        model_used = model_used or model
        rows.append({
            "herb": row["herb"], "drug": row["drug"], "source_pmid": row["source_pmid"],
            "trigger_matched": row["trigger_matched"], "evidence_sentence": row["evidence_sentence"], "human_verdict": row["verdict"].strip(),
            "ai_verdict": ai_verdict, "ai_reason": reason, "ai_model": model,
        })

    with open(AGREEMENT_ROWS_CSV, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    pairs = [(r["human_verdict"], r["ai_verdict"]) for r in rows]
    n = len(pairs)
    agree = sum(1 for a, b in pairs if a == b)
    matrix = {h: {a: sum(1 for x, y in pairs if x == h and y == a) for a in VERDICTS} for h in VERDICTS}
    # Precision/recall of the AI's "confirmed" against the human's.
    ai_conf = sum(1 for _, b in pairs if b == "confirmed")
    hu_conf = sum(1 for a, _ in pairs if a == "confirmed")
    both_conf = sum(1 for a, b in pairs if a == b == "confirmed")
    report = {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": model_used,
        # A row is judged by the next model in hdi.gemini's list when the first
        # is over its quota, so the models actually used are counted.
        "models_used": {m: sum(1 for r in rows if r["ai_model"] == m) for m in sorted({r["ai_model"] for r in rows})},
        "rows": n,
        "agreements": agree,
        "agreement": round(agree / n, 4) if n else None,
        "cohen_kappa": round(cohen_kappa(pairs), 4) if n else None,
        "confusion_matrix_human_by_ai": matrix,
        "confirmed_precision": round(both_conf / ai_conf, 4) if ai_conf else None,
        "confirmed_recall": round(both_conf / hu_conf, 4) if hu_conf else None,
        "method": (
            "The model was given each human-reviewed candidate row from "
            "data/processed/curation_sheet.csv (pair, trigger, negation flag, evidence "
            "sentence, paper title) without the human verdict, under the same rules as "
            "docs/CURATION_GUIDE.md. Its verdicts are compared with the human ones; the "
            "per-row comparison is data/processed/ai_agreement_rows.csv."
        ),
    }
    AGREEMENT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("review", "agreement"))
    parser.add_argument("--limit", type=int, default=None, help="at most this many new model calls")
    args = parser.parse_args()
    if not gemini.is_configured():
        print("GEMINI_API_KEY is not set.", file=sys.stderr)
        return 1
    if args.command == "review":
        rows, called = review(args.limit)
        counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in VERDICTS}
        print(f"{len(rows)} AI-reviewed row(s) ({called} new model calls): {counts}")
        print(f"wrote {AI_SHEET_CSV.relative_to(ROOT)}")
    else:
        report = agreement()
        print(json.dumps({k: v for k, v in report.items() if k != "method"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
