"""Precision of the extraction pipeline, by trigger group, from real curator verdicts.

Objective 5. Every candidate sentence hdi.extract produced went to a human
curator, who recorded one of three verdicts in data/processed/curation_sheet.csv
(docs/CURATION_GUIDE.md):

  confirmed   the sentence describes a real herb-drug interaction
  rejected    it does not (an extractor false positive)
  unclear     it cannot be decided from the abstract alone

Precision here is the share of the candidates the pipeline surfaced that the
curator confirmed. Two figures are reported for every group, because "unclear"
has to be counted somewhere and either choice is a choice:

  precision          confirmed / all reviewed           unclear counts as a miss
  decided_precision  confirmed / (confirmed + rejected)  unclear left out

`precision` is the headline figure; it is the conservative one. Each comes with a
Wilson 95% interval, because most groups hold a few dozen sentences or fewer and
a bare percentage would overstate how much is known.

Recall is NOT measured, and this module says so in its output rather than
leaving the field out. Measuring it would need a gold standard: a person reading
every harvested abstract, including the ones no trigger phrase fired on, and
marking every interaction statement in them. Nobody has done that, so the number
of interactions the pipeline missed is unknown.

    python -m hdi.precision            # write the JSON and print the table
    python -m hdi.precision --check    # exit non-zero if the JSON is stale
"""

import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEET_PATH = ROOT / "data" / "processed" / "curation_sheet.csv"
OUTPUT_PATH = ROOT / "data" / "processed" / "precision_by_trigger_group.json"

VERDICTS = ("confirmed", "rejected", "unclear")

RECALL_NOTE = (
    "Recall is not measured. It would need a gold standard in which a person reads "
    "every harvested abstract, including those no trigger phrase fired on, and marks "
    "every interaction statement. No such annotation exists, so how many documented "
    "interactions the pipeline missed is unknown."
)

DEFINITION_NOTE = (
    "precision = confirmed / all curator-reviewed candidates (unclear counts as not "
    "confirmed). decided_precision = confirmed / (confirmed + rejected). Intervals are "
    "Wilson 95%. Verdicts were recorded by a single curator and have not been "
    "double-annotated, so inter-annotator agreement is also not measured."
)


def wilson_interval(successes, total, z=1.96):
    """Wilson score interval for a binomial proportion, rounded to 4 places.

    Returns (None, None) for an empty sample: an interval over nothing is not
    [0, 1], it is undefined, and saying so is the honest answer.
    """
    if total == 0:
        return None, None
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def _ratio(num, den):
    return None if den == 0 else round(num / den, 4)


def summarise(rows):
    """Counts, both precisions and their intervals for one set of rows."""
    counts = Counter(row["verdict"] for row in rows)
    confirmed = counts.get("confirmed", 0)
    rejected = counts.get("rejected", 0)
    unclear = counts.get("unclear", 0)
    reviewed = confirmed + rejected + unclear
    decided = confirmed + rejected
    low, high = wilson_interval(confirmed, reviewed)
    d_low, d_high = wilson_interval(confirmed, decided)
    return {
        "reviewed": reviewed,
        "confirmed": confirmed,
        "rejected": rejected,
        "unclear": unclear,
        "precision": _ratio(confirmed, reviewed),
        "precision_ci95": [low, high],
        "decided_precision": _ratio(confirmed, decided),
        "decided_precision_ci95": [d_low, d_high],
        "distinct_pmids": len({row["source_pmid"] for row in rows}),
    }


def load_sheet(path=SHEET_PATH):
    """Read the curation sheet and refuse a row without a valid verdict.

    A blank verdict means the sheet has not been fully reviewed, and a precision
    computed over a partly reviewed sheet would be a different number from the
    one this module claims to report.
    """
    with open(path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    bad = [
        (index + 2, row.get("verdict", ""))
        for index, row in enumerate(rows)
        if row.get("verdict", "").strip().lower() not in VERDICTS
    ]
    if bad:
        listed = ", ".join(f"line {line}: {value!r}" for line, value in bad[:10])
        raise ValueError(
            f"{len(bad)} row(s) in {path.name} have no valid verdict ({listed}). "
            "Precision is computed only over a fully reviewed sheet."
        )
    for row in rows:
        row["verdict"] = row["verdict"].strip().lower()
    return rows


def _grouped(rows, key, order=None):
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    names = list(order) if order else sorted(groups)
    names += sorted(name for name in groups if name not in names)
    return [{key: name, **summarise(groups[name])} for name in names if name in groups]


def evaluate(rows):
    """The full report: overall, by trigger group and by the other slices."""
    from hdi.lexicon import TRIGGER_LEXICON

    by_group = _grouped(rows, "trigger_group", order=TRIGGER_LEXICON)
    # Groups the lexicon defines but that produced no candidate are listed with
    # zero reviewed rather than dropped: "this group never fired" is a finding.
    seen = {entry["trigger_group"] for entry in by_group}
    for group in TRIGGER_LEXICON:
        if group not in seen:
            by_group.append({"trigger_group": group, **summarise([])})

    by_trigger = _grouped(rows, "trigger_matched")
    by_trigger.sort(key=lambda entry: (-entry["reviewed"], entry["trigger_matched"]))

    return {
        "source": "data/processed/curation_sheet.csv",
        "overall": summarise(rows),
        "by_trigger_group": by_group,
        "by_priority_tier": _grouped(rows, "priority_tier", order=("priority", "standard")),
        "by_drug_class": _grouped(rows, "drug_class"),
        "by_negation_flag": _grouped(rows, "negated", order=("False", "True")),
        "by_trigger_phrase": by_trigger,
        "recall_measured": False,
        "recall_note": RECALL_NOTE,
        "definition_note": DEFINITION_NOTE,
    }


def _pct(value):
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _ci(pair):
    low, high = pair
    return "n/a" if low is None else f"{low * 100:.0f}–{high * 100:.0f}%"


def markdown_table(report):
    """The by-trigger-group table, as it appears in docs/EVALUATION.md."""
    lines = [
        "| Trigger group | Reviewed | Confirmed | Rejected | Unclear | Precision | 95% CI | Decided precision |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for entry in report["by_trigger_group"] + [{"trigger_group": "**All groups**", **report["overall"]}]:
        lines.append(
            f"| {entry['trigger_group']} | {entry['reviewed']} | {entry['confirmed']} | "
            f"{entry['rejected']} | {entry['unclear']} | {_pct(entry['precision'])} | "
            f"{_ci(entry['precision_ci95'])} | {_pct(entry['decided_precision'])} |"
        )
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Precision by trigger group.")
    parser.add_argument("--check", action="store_true", help="fail if the JSON on disk is stale")
    args = parser.parse_args(argv)

    report = evaluate(load_sheet())
    rendered = json.dumps(report, indent=2) + "\n"

    if args.check:
        current = OUTPUT_PATH.read_text(encoding="utf-8") if OUTPUT_PATH.exists() else ""
        if current != rendered:
            print(f"{OUTPUT_PATH} is stale; run `python -m hdi.precision`.", file=sys.stderr)
            return 1
        print("precision report is current")
        return 0

    OUTPUT_PATH.write_text(rendered, encoding="utf-8")
    print(markdown_table(report))
    print()
    print(RECALL_NOTE)
    print(f"\nWrote {OUTPUT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
