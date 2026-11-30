# Q&A defense: the four mid-sem questions

Assume the panel asks the same four questions again, more pointedly. Every team
member should be able to give the **one-liner** without looking at a slide, and
then back it with the **evidence** if pressed.

Tone: the feedback was fair given how the mid-sem talk framed the project.
Acknowledge that, then show the design already answers it. Never defensive.

---

## 1. "PubMed is not reliable."

**One-liner:** *"Agreed — PubMed is an index, not an authority. We never treat a
PubMed hit as a fact: the pipeline only proposes candidates, and a human curator's
verdict is required before anything is shown."*

If pressed:

* PubMed indexes peer-reviewed biomedical journals. It is where the literature is
  found, not what makes a claim true.
* Algorithm 1 (extraction) only **proposes** candidate sentences. Algorithm 2
  (curation) requires a recorded human verdict — confirmed, rejected or unclear.
* We measured how much the raw candidates can be trusted: **28 of 84 (33%)**
  were confirmed. Two thirds were rejected. That number is *why* the human step
  exists (docs/EVALUATION.md).
* Every answer on screen shows the PMIDs it rests on, linked to PubMed, so
  anyone can check the source.

## 2. "A recommendation system can't be trusted."

**One-liner:** *"It isn't a recommender. Nothing is shown to a user without a
human-recorded verdict and a citation — the model only triages, it never
publishes."*

If pressed:

* The primary screen is the **pair checker**: one specific herb + one specific
  drug → a verdict (confirmed / no documented interaction / uncertain), a
  confidence badge saying who verified it, and the PubMed IDs.
* It never tells anyone what to take, stop, or how much. The Q&A layer
  explicitly declines "what should I take" and "is it safe" questions.
* "No documented interaction" is always labelled *not a safety claim*, with how
  many abstracts were searched.
* The mid-sem talk opened on the free-text "describe your problem" screen. That
  framing was ours to fix: that screen is now a secondary "Topic lookup", labelled
  as a convenience layer and not a recommender.

## 3. "Ayurveda is not scientifically proven, so this is impractical."

**One-liner:** *"We make no claim that Ayurveda works. We map documented
pharmacological interactions — a drug-safety question that matters precisely
because people take these herbs with their prescriptions, whether or not the
herbs work."*

If pressed:

* Example: a herb compound that inhibits a liver enzyme (e.g. CYP3A4, CYP2C9)
  that also metabolises a drug can raise that drug's blood level. That is
  pharmacology, not tradition.
* Example from our data: garlic + warfarin is confirmed by a curator across
  4 abstracts (bleeding risk / raised INR).
* The relevance is usage, not efficacy: if patients co-use herbs and drugs, a
  clinician needs to know about documented interactions.
* The project's scope excludes efficacy claims by design; the topic lookup shows
  "recorded uses" only as reference data, flagged as not expert-reviewed.

## 4. "Use real, pre-built models like BioBART."

**One-liner:** *"We tried it. On the same 100 abstracts, pretrained BioBERT and
PubMedBERT interaction models were far more precise but dropped about 60% of the
interactions our curator confirmed and found nothing new — so the lexicon stays
as the candidate generator, and the transformer score is now a way to order the
curator's queue."*

If pressed (benchmark/BENCHMARK.md):

* Models: `jialicheng/ddi_biobert` (BioBERT v1.1) and
  `jialicheng/ddi-pubmedbert-abstract` (PubMedBERT), both fine-tuned on the
  DDI-2013 interaction-extraction corpus. BioBART itself is generative and has no
  released extraction checkpoint; a generative extractor would also need its
  output re-grounded in the source text.
* As a filter on the 84 curated candidates: BioBERT kept 10, **all confirmed
  (100%)** but retained only **36%** of confirmed rows; PubMedBERT kept 13
  (85% precise), retained **39%**.
* Abstracts a transformer found that the lexicon missed: **0** for both.
* As a ranker: sorting the queue by transformer probability gives **precision@10
  = 1.0** vs 0.1 for the current order. That is a safe improvement — it changes
  only what a human reads first.
* Why the lexicon stays: every candidate is tied to literal text (traceable), it
  cannot invent a span, it surfaced everything the transformers did, and it is
  cheap to audit.

---

## Likely follow-ups

| Question | Answer |
|---|---|
| What is your recall? | **Not measured**, and we say so. It needs a gold standard where someone reads every abstract, including ones no trigger fired on. We report precision only. |
| Who is the curator? Is one enough? | One curator; inter-annotator agreement is not measured. A second annotator on the 84 rows is the first thing we would add. |
| Why is precision only 33%? | Trigger phrases like "synergistic" and "increased risk of" fire on efficacy and disease-risk sentences (8–11% precision). General-interaction phrases are ~62%. This is exactly why the curator step exists. |
| Is "no documented interaction" safe? | No. It means the pipeline and curator found nothing in the abstracts searched. Every such answer says it is not a safety claim. |
| How many interactions are documented? | 10 herb–drug pairs, from 28 confirmed sentences across 29 distinct PMIDs, out of 520 pairs searched and 1,240 abstracts. |
| Could the transformer replace the curator? | No. Even at 100% precision on its kept rows it would have hidden 64% of confirmed interactions. And the design principle is that a model never publishes. |
| Why not fine-tune on your own data? | 84 labelled sentences is far too few to fine-tune a 110M-parameter model. More curated verdicts would make it possible. |
| Is the Q&A layer an LLM? | No. It matches herb and drug names from the reference tables and fills answers from stored records. Every answer names its record and PMIDs; anything else is declined. |
| What if the live demo fails? | Fallback screen recording: docs/presentation/demo-walkthrough.webm. |
