# Benchmark: lexicon pipeline vs. pretrained biomedical transformers

At the mid-semester review the panel asked why the project did not use a
"real, pre-built model like BioBART". This is the measured answer. Both
approaches were run on the **same fixed sample of 100 abstracts** from the
project's own corpus and scored against the **curator's real verdicts**.

Everything below is produced by `benchmark/run_benchmark.py`; the raw numbers
are in [`results/results.json`](results/results.json).

## What was compared

| | Pipeline A: production | Pipeline B: transformer |
|---|---|---|
| Model | scispaCy `en_ner_bc5cdr_md` + trigger lexicon + ±1 sentence window + negation check | BERT relation classifier fine-tuned on the DDI-2013 drug–drug interaction corpus |
| Checkpoints | — | `jialicheng/ddi_biobert` (BioBERT v1.1, 108 M params), `jialicheng/ddi-pubmedbert-abstract` (PubMedBERT/BiomedBERT, 109 M params) |
| Unit | a trigger phrase with the herb and drug named within ±1 sentence | each sentence naming both (or two adjacent sentences that do between them), with both mentions masked as `@DRUG$` |
| Output | candidate sentence + trigger group | one of *none / mechanism / advise / effect / int* |

**Why these models and not BioBART itself.** BioBART is a generative model;
as released it is not an extractor, and there is no public BioBART checkpoint
fine-tuned for interaction extraction. The closest ready-made thing to "a
pre-built biomedical model that extracts interactions" is a BioBERT or
PubMedBERT encoder fine-tuned on DDI-2013, which is what was used. A generative
extractor would also need its output re-grounded in the source text before a
curator could trust it, which is the property this project is built around.

**Label order.** The checkpoints ship with generic `LABEL_0..4`. The mapping
(0 = none, 1 = mechanism, 2 = advise, 3 = effect, 4 = int) was established by
probing with textbook DDI sentences and confirmed by the class balance of the
checkpoints' own saved evaluation logits (index 0 ≈ 81 % of predictions, the
DDI-2013 negative rate).

## The sample

* 100 abstracts, fixed by seed 2026 ([`results/sample.json`](results/sample.json)).
* All 48 abstracts that have curator verdicts are included, so every verdict
  can be used as a label; the other 52 are a seeded random draw from the 1,191
  records where both the herb and the drug are actually named.
* **The sample is therefore enriched** for abstracts the lexicon fired on. That
  favours neither pipeline's precision, but it means the candidate counts below
  are not corpus-wide rates.
* Sanity check: on this sample Pipeline A reproduces the curation sheet exactly
  (84 candidate rows across 48 abstracts).

## Results

### 1. How many candidates each surfaces

| | Candidates | Abstracts with ≥1 candidate | Abstracts only this pipeline found |
|---|---:|---:|---:|
| A: lexicon (production) | 84 | 48 | 38–42 |
| B: BioBERT-DDI | 9 | 6 | **0** |
| B: PubMedBERT-DDI | 14 | 10 | **0** |

Neither transformer surfaced a single abstract the lexicon pipeline had missed.
Every abstract they flagged was already in the curation queue.

### 2. Scored against the curator's verdicts

Each transformer classified the exact evidence text the curator reviewed for
all 84 candidates. Read this as "what if the transformer had been used as a
filter before the curator".

| | Kept | Confirmed among kept | Precision of kept (95 % CI) | Share of curator-confirmed rows retained |
|---|---:|---:|---:|---:|
| A alone (no filter) | 84 | 28 | 33.3 % (24–44 %) | 100 % |
| A → BioBERT-DDI | 10 | 10 | **100 %** (72–100 %) | **36 %** (10 of 28) |
| A → PubMedBERT-DDI | 13 | 11 | **85 %** (58–96 %) | **39 %** (11 of 28) |

The transformers are far more precise, and they throw away about **six in ten
of the interactions a human confirmed**. Neither flagged any of the 4 rows the
curator marked unclear.

### 3. As a ranking signal for the curation queue

Instead of filtering, the transformer's interaction probability can be used to
**order** the curator's queue. On the same 84 candidates:

| Queue order | Precision @10 | Precision @20 | Average precision |
|---|---:|---:|---:|
| Production order (priority tier, then sheet order) | 0.10 | 0.10 | 0.25 |
| Random order (expected) | 0.33 | 0.33 | 0.33 |
| By BioBERT-DDI probability | **1.00** | 0.60 | **0.64** |
| By PubMedBERT-DDI probability | **1.00** | 0.55 | 0.59 |

The current "priority tier" ordering is *worse than random* on these verdicts —
consistent with the precision-by-trigger-group finding that the
"priority" groups (risk_increase, pharmacokinetic) are less precise than
general_interaction ([docs/EVALUATION.md](../docs/EVALUATION.md)).

### 4. Manual spot-check

No abstract was found by a transformer alone, so the spot-check covers where
the two disagree on the same evidence: every curated candidate either model
flagged (8 distinct units) and a seeded sample of 10 curator-confirmed units
both models passed over. Notes are in
[`results/spot_check.csv`](results/spot_check.csv).

> These spot-check notes were written during the benchmark run and should be
> confirmed by a team curator before they are quoted.

* **Transformer positives: 7 of 8 correct.** The one false positive
  (ginger/insulin) is a sentence about gingerol raising the body's own insulin
  secretion; the model cannot tell the hormone from the drug. The curator had
  already rejected it.
* **Transformer misses fall into four patterns:**
  1. the interaction is stated **across two sentences** (piperine → CYP → warfarin);
  2. **titles and study-design sentences** ("pharmacokinetic interaction of X
     with CYP3A4 (amlodipine) in rats");
  3. herbs named inside **long review-article lists**;
  4. a **masking artefact on our side**: the first mention of the drug is in a
     different clause from the herb, so the model is shown the wrong pair
     (two garlic–warfarin rows). This is fixable, but it is the kind of silent
     failure that makes a learned extractor harder to audit than a lexicon hit.

### 5. Cost

| | Load | Run on 100 abstracts (CPU, 4 cores) | Needs |
|---|---:|---:|---|
| A | 10–15 s | 4–5 s | scispaCy model, ~190 MB on disk |
| B (each) | 1–4 s | 12–20 s (incl. A's sentence split) | PyTorch (~2 GB installed) + 440 MB checkpoint |

Timings vary between runs; the figures are from two runs on the same machine.

## What we conclude

1. **We tried the suggestion.** Two pre-built biomedical transformers
   (BioBERT and PubMedBERT, fine-tuned for drug interaction extraction) were run
   on the same data and scored against human verdicts.
2. **As a replacement extractor, they lose too much.** They would have discarded
   ~60 % of the interactions our curator confirmed, and found nothing the
   lexicon missed. For a safety lookup tool, silently dropping documented
   interactions is the worse failure.
3. **As a ranking signal, they help.** Ordering the curation queue by
   transformer probability puts confirmed interactions first (precision @10 of
   1.0 vs 0.1). That is a cheap, safe improvement because it changes only the
   order a human reads in, not what is published.
4. **So the lexicon stays as the candidate generator, for stated reasons:**
   every candidate is tied to a literal trigger phrase and literal herb and
   drug mentions (fully traceable); it cannot invent a span; it surfaced every
   abstract either transformer did; and it is cheap to audit. The transformer
   score is recorded as future work for queue ordering.
5. **Neither model publishes anything.** Whatever produces candidates, a
   human-recorded verdict is still required before anything reaches a user.

## Limitations

* 100 abstracts and 84 curated candidates. The intervals above are wide.
* Single curator; inter-annotator agreement is not measured.
* Recall of either pipeline against all interactions in the corpus is not
  measured (no gold standard exists; see docs/EVALUATION.md).
* The DDI-2013 checkpoints were trained on drug–drug sentences; herbs are out
  of their training distribution. A model fine-tuned on herb–drug sentences
  might do better, and the curated sheet (84 labelled rows) is too small to
  train one.
* The checkpoints are community fine-tunes with brief model cards; their
  reported DDI-2013 accuracy (≈ 95 %) was not re-verified here.

## Reproduce

```
python3.11 -m venv .venv-bench && . .venv-bench/bin/activate
python -m pip install -r requirements.txt -r requirements-benchmark.txt
HF_HUB_DISABLE_XET=1 python benchmark/run_benchmark.py
```
