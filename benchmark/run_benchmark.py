"""Benchmark: the scispaCy + trigger-lexicon pipeline against pretrained biomedical transformers.

This answers the mid-semester suggestion to "use real, pre-built models like
BioBART" with a measurement rather than an argument. Both approaches run over
the same fixed sample of abstracts already in data/raw/raw_abstracts.json, and
both are scored against the only real labels this project has: the curator's
verdicts in data/processed/curation_sheet.csv.

Pipelines
---------
A  lexicon   The production pipeline, unchanged: hdi.extract with scispaCy
             en_ner_bc5cdr_md for sentences and parsing, the trigger lexicon,
             the +/-1 sentence window and the negation check.

B  transformer  A BERT-family relation classifier fine-tuned on the DDI-2013
             corpus (drug-drug interaction extraction from biomedical text).
             For every sentence that names both the herb and the drug (or a pair
             of adjacent sentences that do between them) the two mentions are
             masked as @DRUG$, the standard DDI input format, and the model
             predicts one of: no interaction, mechanism, advise, effect, int.
             Anything but "no interaction" is a candidate. Two checkpoints:
               jialicheng/ddi_biobert              (BioBERT v1.1 base)
               jialicheng/ddi-pubmedbert-abstract  (PubMedBERT / BiomedBERT base)

Measurements
------------
1. How many candidates each surfaces on the sample, and on how many abstracts.
2. Against curator verdicts: each transformer classifies the exact evidence text
   the curator reviewed for every candidate in the sample. That shows what a
   transformer would have done as a triage step, scored by human labels.
3. Abstracts where only the transformer fired are written to a spot-check sheet
   for manual review; the lexicon never surfaced them, so no curator label exists.
4. Wall-clock time for each pipeline on the sample.

Usage (needs requirements-benchmark.txt, which the API does not):

    HF_HUB_DISABLE_XET=1 python benchmark/run_benchmark.py

Outputs go to benchmark/results/. The sample is fixed by SAMPLE_SEED, so a re-run
uses the same 100 abstracts.
"""

import argparse
import csv
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hdi.extract import (  # noqa: E402
    NER_MODEL,
    check_mention,
    extract_rows_from_doc,
    load_herb_terms,
    strip_inline_tags,
)
from hdi.matching import find_drug_mention, find_herb_mention  # noqa: E402

RAW_PATH = ROOT / "data" / "raw" / "raw_abstracts.json"
SHEET_PATH = ROOT / "data" / "processed" / "curation_sheet.csv"
OUT_DIR = ROOT / "benchmark" / "results"

SAMPLE_SIZE = 100
SAMPLE_SEED = 2026
SPOT_CHECK_SIZE = 20

MODELS = {
    "biobert_ddi": "jialicheng/ddi_biobert",
    "pubmedbert_ddi": "jialicheng/ddi-pubmedbert-abstract",
}
# Label order established by probing both checkpoints with textbook DDI sentences
# and by the class balance of their saved evaluation logits (index 0 is ~81% of
# predictions, matching the DDI-2013 negative rate). See BENCHMARK.md.
DDI_LABELS = ["none", "mechanism", "advise", "effect", "int"]
MASK = "@DRUG$"


def record_key(record):
    return (record["herb_name"], record["drug_name"], str(record["pmid"]))


def build_sample(records, herb_terms, curated_keys):
    """All mention-verified records the curator saw, topped up at random to 100.

    The curated records are all included so that every curator verdict on these
    abstracts can be used as a label. The rest are a seeded random draw from the
    other mention-verified records. The sample is therefore enriched for
    abstracts the lexicon fired on, and BENCHMARK.md says so.
    """
    verified = []
    for record in records:
        text, status = check_mention(record, herb_terms)
        if status["herb_mention"] and status["drug_mention"]:
            verified.append(record)
    seen, unique = set(), []
    for record in verified:
        if record_key(record) not in seen:
            seen.add(record_key(record))
            unique.append(record)
    curated = [r for r in unique if record_key(r) in curated_keys]
    rest = [r for r in unique if record_key(r) not in curated_keys]
    rng = random.Random(SAMPLE_SEED)
    rng.shuffle(rest)
    sample = curated + rest[: max(0, SAMPLE_SIZE - len(curated))]
    return sample[:SAMPLE_SIZE], len(unique)


def _find_span(term, text):
    """First case-insensitive whole-ish occurrence of term in text, or None."""
    match = re.search(re.escape(term), text, flags=re.IGNORECASE)
    return (match.start(), match.end()) if match else None


def _stem_span(term, text):
    """Span of the word a stem-fallback match picked, e.g. 'Guggulu' for 'Guggul'."""
    _term, kind = find_herb_mention([term], text)
    if kind and kind.startswith("stem:"):
        word = kind.split(":", 1)[1]
        match = re.search(r"\b" + re.escape(word) + r"\b", text, flags=re.IGNORECASE)
        if match:
            return match.start(), match.end()
    return None


def mask_pair(text, herb_terms, drug_name):
    """Replace the first herb mention and the first drug mention with @DRUG$.

    Returns None if either side cannot be located, or if the two mentions
    overlap (a herb term that contains the drug name, say).
    """
    herb_span = None
    for term in herb_terms:
        herb_span = _find_span(term, text)
        if herb_span:
            break
    if herb_span is None:
        for term in herb_terms:
            if " " not in term:
                herb_span = _stem_span(term, text)
                if herb_span:
                    break
    drug_span = _find_span(drug_name, text) or _stem_span(drug_name, text)
    if herb_span is None or drug_span is None:
        return None
    if herb_span[0] < drug_span[1] and drug_span[0] < herb_span[1]:
        return None
    spans = sorted([herb_span, drug_span])
    out = text[: spans[0][0]] + MASK + text[spans[0][1] : spans[1][0]] + MASK + text[spans[1][1] :]
    return out


def transformer_units(doc, record, herb_terms):
    """Sentence-level units naming both sides, plus adjacent-sentence pairs.

    Sentence level is the DDI-2013 setting. Adjacent pairs are added only where
    neither sentence alone names both, so the transformer sees roughly the same
    cross-sentence context the lexicon's +/-1 window does.
    """
    sents = [s.text.strip() for s in doc.sents]
    units = []
    both = []
    for sent in sents:
        has_herb = find_herb_mention(herb_terms, sent)[0] is not None
        has_drug = find_drug_mention(record["drug_name"], sent)[0] is not None
        both.append((has_herb, has_drug))
        if has_herb and has_drug:
            units.append(sent)
    for i in range(len(sents) - 1):
        (h1, d1), (h2, d2) = both[i], both[i + 1]
        if (h1 and d1) or (h2 and d2):
            continue
        if (h1 or h2) and (d1 or d2):
            units.append(f"{sents[i]} {sents[i + 1]}")
    return units


class DDIClassifier:
    def __init__(self, model_id, batch_size=16):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.torch = torch
        self.model_id = model_id
        self.tokenizer = AutoTokenizer.from_pretrained(model_id)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_id).eval()
        self.batch_size = batch_size
        self.parameters = sum(p.numel() for p in self.model.parameters())

    def predict(self, texts):
        out = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            enc = self.tokenizer(batch, return_tensors="pt", padding=True, truncation=True, max_length=256)
            with self.torch.no_grad():
                probs = self.model(**enc).logits.softmax(-1)
            for row in probs.tolist():
                best = max(range(len(row)), key=row.__getitem__)
                out.append({"label": DDI_LABELS[best], "prob": round(row[best], 4),
                            "p_interaction": round(1 - row[0], 4)})
        return out


def ranking_metrics(hits):
    """Precision at 10 and 20 and average precision for a ranked list of booleans."""
    total = sum(hits)
    found, ap = 0, 0.0
    for rank, hit in enumerate(hits, start=1):
        if hit:
            found += 1
            ap += found / rank
    return {
        "precision_at_10": round(sum(hits[:10]) / 10, 4),
        "precision_at_20": round(sum(hits[:20]) / 20, 4),
        "average_precision": round(ap / total, 4) if total else None,
    }


def wilson(successes, total, z=1.96):
    if total == 0:
        return None, None
    import math

    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--limit-models", nargs="*", default=list(MODELS))
    args = parser.parse_args(argv)

    import spacy

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records = json.loads(RAW_PATH.read_text(encoding="utf-8"))
    herb_terms_by_name = load_herb_terms()
    with open(SHEET_PATH, encoding="utf-8", newline="") as handle:
        sheet = list(csv.DictReader(handle))
    curated_keys = {(r["herb"], r["drug"], r["source_pmid"]) for r in sheet}

    sample, eligible = build_sample(records, herb_terms_by_name, curated_keys)
    sample_keys = {record_key(r) for r in sample}
    (OUT_DIR / "sample.json").write_text(
        json.dumps([{"herb": k[0], "drug": k[1], "pmid": k[2]} for k in map(record_key, sample)], indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Sample: {len(sample)} abstracts ({len(curated_keys & sample_keys)} with curator verdicts) "
          f"from {eligible} mention-verified records")

    # ---- Pipeline A: the production lexicon pipeline ------------------------
    t0 = time.perf_counter()
    nlp = spacy.load(NER_MODEL)
    load_a = time.perf_counter() - t0
    t0 = time.perf_counter()
    texts = [strip_inline_tags(f"{r.get('title', '')} {r.get('abstract', '')}").strip() for r in sample]
    docs = list(nlp.pipe(texts))
    rows_a = []
    for record, doc in zip(sample, docs):
        terms = herb_terms_by_name.get(record["herb_name"], [record["herb_name"]])
        rows_a.extend(extract_rows_from_doc(doc, record, terms))
    run_a = time.perf_counter() - t0

    # Sanity: on the curated records, A must reproduce the curation sheet.
    reproduced = Counter((r["herb"], r["drug"], r["source_pmid"]) for r in rows_a)
    expected = Counter((r["herb"], r["drug"], r["source_pmid"]) for r in sheet)
    a_matches_sheet = all(reproduced[k] == v for k, v in expected.items())

    # ---- Pipeline B units (shared by both checkpoints) -----------------------
    units = []  # (record_index, text, masked)
    for index, (record, doc) in enumerate(zip(sample, docs)):
        terms = herb_terms_by_name.get(record["herb_name"], [record["herb_name"]])
        for unit in transformer_units(doc, record, terms):
            masked = mask_pair(unit, terms, record["drug_name"])
            if masked:
                units.append((index, unit, masked))

    # Curator-reviewed evidence, masked the same way.
    curated_items = []
    for row in sheet:
        terms = herb_terms_by_name.get(row["herb"], [row["herb"]])
        masked = mask_pair(row["evidence_sentence"], terms, row["drug"])
        curated_items.append((row, masked))

    results = {
        "sample": {
            "size": len(sample),
            "seed": SAMPLE_SEED,
            "with_curator_verdicts": len(curated_keys & sample_keys),
            "eligible_records": eligible,
            "composition": "all mention-verified records with curator verdicts, plus a seeded random draw "
                           "from the remaining mention-verified records",
        },
        "lexicon": {
            "name": "scispaCy en_ner_bc5cdr_md + trigger lexicon (production pipeline)",
            "candidates": len(rows_a),
            "abstracts_with_candidates": len({(r["herb"], r["drug"], r["source_pmid"]) for r in rows_a}),
            "load_seconds": round(load_a, 2),
            "run_seconds": round(run_a, 2),
            "reproduces_curation_sheet": a_matches_sheet,
            "by_trigger_group": dict(Counter(r["trigger_group"] for r in rows_a)),
        },
        "transformers": {},
        "transformer_units_considered": len(units),
        "curated_rows": len(sheet),
        "curated_rows_maskable": sum(1 for _, m in curated_items if m),
    }

    lexicon_records = {(r["herb"], r["drug"], r["source_pmid"]) for r in rows_a}
    spot_rows = []
    unit_rows = []
    curated_review_rows = []

    for short in args.limit_models:
        model_id = MODELS[short]
        t0 = time.perf_counter()
        clf = DDIClassifier(model_id)
        load_b = time.perf_counter() - t0

        t0 = time.perf_counter()
        preds = clf.predict([masked for _, _, masked in units])
        run_b = time.perf_counter() - t0 + run_a  # B also needs the sentence split from A's spaCy pass

        positives = [(units[i], p) for i, p in enumerate(preds) if p["label"] != "none"]
        pos_records = {record_key(sample[u[0]]) for u, _ in positives}
        for (index, unit, masked), pred in zip(units, preds):
            unit_rows.append({"model": short, **dict(zip(("herb", "drug", "pmid"), record_key(sample[index]))),
                              "label": pred["label"], "p_interaction": pred["p_interaction"], "unit": unit})

        # Curator-label comparison on the exact evidence the curator reviewed.
        maskable = [(row, m) for row, m in curated_items if m]
        curated_preds = clf.predict([m for _, m in maskable])
        table = defaultdict(Counter)
        for (row, _), pred in zip(maskable, curated_preds):
            table[row["verdict"]][pred["label"] != "none"] += 1
        flagged = sum(table[v][True] for v in table)
        confirmed_flagged = table["confirmed"][True]
        confirmed_total = sum(table["confirmed"].values())
        lo, hi = wilson(confirmed_flagged, flagged)

        # Per trigger group: does the filter change precision?
        by_group = defaultdict(Counter)
        for (row, _), pred in zip(maskable, curated_preds):
            g = by_group[row["trigger_group"]]
            g["reviewed"] += 1
            g["confirmed"] += row["verdict"] == "confirmed"
            if pred["label"] != "none":
                g["kept"] += 1
                g["kept_confirmed"] += row["verdict"] == "confirmed"

        # Ranking: would ordering the curation queue by p_interaction put the
        # confirmed rows first? Compared with the production order (priority
        # tier, then sheet order) and with the expected value of a random order.
        labels_by_score = sorted(
            ((pred["p_interaction"], row["verdict"] == "confirmed") for (row, _), pred in zip(maskable, curated_preds)),
            key=lambda item: -item[0],
        )
        production_order = [row["verdict"] == "confirmed" for row, _ in maskable]
        ranking = {
            "transformer_order": ranking_metrics([hit for _, hit in labels_by_score]),
            "production_order": ranking_metrics(production_order),
            "random_order_expected_precision": round(sum(production_order) / len(production_order), 4),
        }

        for (row, _), pred in zip(maskable, curated_preds):
            curated_review_rows.append({
                "model": short, "herb": row["herb"], "drug": row["drug"], "pmid": row["source_pmid"],
                "trigger_group": row["trigger_group"], "curator_verdict": row["verdict"],
                "predicted_label": pred["label"], "p_interaction": pred["p_interaction"],
                "unit": row["evidence_sentence"],
            })

        results["transformers"][short] = {
            "model_id": model_id,
            "parameters": clf.parameters,
            "load_seconds": round(load_b, 2),
            "run_seconds": round(run_b, 2),
            "candidates": len(positives),
            "abstracts_with_candidates": len(pos_records),
            "by_label": dict(Counter(p["label"] for _, p in positives)),
            "overlap_abstracts_with_lexicon": len(pos_records & lexicon_records),
            "abstracts_only_transformer": len(pos_records - lexicon_records),
            "abstracts_only_lexicon": len(lexicon_records - pos_records),
            "as_filter_on_curated_candidates": {
                "verdict_x_flagged": {v: {"flagged": table[v][True], "not_flagged": table[v][False]}
                                      for v in ("confirmed", "rejected", "unclear")},
                "kept": flagged,
                "precision_of_kept": None if not flagged else round(confirmed_flagged / flagged, 4),
                "precision_of_kept_ci95": [lo, hi],
                "confirmed_retained": None if not confirmed_total else round(confirmed_flagged / confirmed_total, 4),
                "by_trigger_group": {k: dict(v) for k, v in by_group.items()},
            },
            "ranking_curated_candidates": ranking,
        }

        # Spot-check sheet: abstracts only this transformer fired on.
        only = sorted(pos_records - lexicon_records)
        for key in only:
            best = max(((u, p) for u, p in positives if record_key(sample[u[0]]) == key),
                       key=lambda item: item[1]["p_interaction"])
            spot_rows.append({"model": short, "herb": key[0], "drug": key[1], "pmid": key[2],
                              "predicted_label": best[1]["label"], "p_interaction": best[1]["p_interaction"],
                              "unit": best[0][1]})

    # Spot-check sheet. No abstract was surfaced by a transformer alone (see
    # abstracts_only_transformer), so the manual check covers the two places the
    # pipelines disagree on the same evidence: every curated candidate either
    # model flagged, and a seeded sample of curator-confirmed candidates that
    # both models passed over.
    by_unit = defaultdict(dict)
    for row in curated_review_rows:
        key = (row["herb"], row["drug"], row["pmid"], row["unit"])
        by_unit[key][row["model"]] = row
    flagged_rows, missed_rows = [], []
    for key, per_model in by_unit.items():
        any_row = next(iter(per_model.values()))
        flagged_by = sorted(m for m, r in per_model.items() if r["predicted_label"] != "none")
        entry = {
            "herb": key[0], "drug": key[1], "pmid": key[2],
            "trigger_group": any_row["trigger_group"], "curator_verdict": any_row["curator_verdict"],
            "flagged_by": "+".join(flagged_by) or "none",
            "labels": "; ".join(f"{m}={r['predicted_label']}:{r['p_interaction']}" for m, r in sorted(per_model.items())),
            "unit": key[3],
        }
        if flagged_by:
            flagged_rows.append(entry)
        elif any_row["curator_verdict"] == "confirmed":
            missed_rows.append(entry)
    rng = random.Random(SAMPLE_SEED)
    rng.shuffle(missed_rows)
    spot_final = sorted(flagged_rows, key=lambda r: (r["herb"], r["drug"], r["pmid"])) + missed_rows[:10]
    results["spot_check"] = {
        "abstracts_only_transformer_union": len({(r["herb"], r["drug"], r["pmid"]) for r in spot_rows}),
        "curated_candidates_flagged_by_any_model": len(flagged_rows),
        "confirmed_candidates_missed_by_both": len(missed_rows),
        "spot_checked": len(spot_final),
    }

    with open(OUT_DIR / "spot_check.csv", "w", encoding="utf-8", newline="") as handle:
        fields = ["herb", "drug", "pmid", "trigger_group", "curator_verdict", "flagged_by", "labels", "unit",
                  "review_note"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in spot_final:
            writer.writerow({**row, "review_note": ""})

    with open(OUT_DIR / "curated_candidates_scored.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(curated_review_rows[0]))
        writer.writeheader()
        writer.writerows(curated_review_rows)

    with open(OUT_DIR / "transformer_units.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["model", "herb", "drug", "pmid", "label", "p_interaction", "unit"])
        writer.writeheader()
        writer.writerows(unit_rows)

    (OUT_DIR / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
