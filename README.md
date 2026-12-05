# Ayurveda Herb–Drug Interaction Database

**A citation-backed lookup tool: check whether a specific Ayurvedic herb and a
specific drug have a documented interaction, verified by a human curator, with
the source always shown.**

Built using NLP-assisted curation of PubMed abstracts. The NLP only proposes
candidate sentences; nothing is shown as an interaction until a curator has
recorded a verdict on it.

## What this is, and what it is not

| It is | It is not |
|---|---|
| A **lookup**: one herb + one drug → a verdict (confirmed / no documented interaction / uncertain), a confidence badge and the PubMed IDs behind it | A recommender. It never says what to take, stop, or how much |
| A **drug-safety** question: does a herb compound affect, say, a liver enzyme that also clears the drug? | A claim that Ayurveda works. The project makes no efficacy claim at all |
| Built on PubMed as an **index** of peer-reviewed literature, with a human verdict on every shown record | A system that treats a PubMed hit as a fact. The model triages; it never publishes |
| Honest about absence: "no documented interaction" says what was searched | A safety certificate. No finding is never reported as "safe" |

Measured, not asserted:

* **Precision** of the extraction stage, from the curator's verdicts: 28 of 84
  candidates confirmed (33%, 95% CI 24–44%), broken down by trigger group.
  **Recall is not measured.** See [docs/EVALUATION.md](docs/EVALUATION.md).
* **Benchmark** against pretrained biomedical transformers (BioBERT and
  PubMedBERT fine-tuned for interaction extraction) on a fixed 100-abstract
  sample. See [benchmark/BENCHMARK.md](benchmark/BENCHMARK.md).

**Live app:** https://hdi-lookup-web.onrender.com (API: https://hdi-lookup-api.onrender.com;
AI answers: https://hdi-lookup-ai.onrender.com, the same API in a US region, because
Gemini does not accept requests from the Singapore region).
Free-plan services sleep after ~15 minutes idle; the first visit can take up to a minute.

Final-presentation material: [docs/presentation/](docs/presentation/).

## Overview

This project collects and structures evidence of interactions between Ayurvedic herbs
and conventional drug classes. Candidate interactions are identified from PubMed
abstracts using NLP-assisted extraction, then curated against a fixed set of reference
herbs and drug classes so that every entry in the database can be traced back to its
source literature.

## Scope

The reference set is frozen at 45 Ayurvedic herbs, 3 conventional drug classes, and
18 example drugs across those classes (see `data/reference/herbs.csv` and
`data/reference/drug_classes.csv`).

The first 40 herbs and 13 drugs were curated by a human reviewer. Five herbs
(Kapikacchu, Daruharidra, Mandukaparni, Gokshura, Kalonji) and five drugs
(Rivaroxaban, Apixaban, Sitagliptin, Gliclazide, Atorvastatin) were added later.
Their candidate interaction sentences were judged by an AI model (Google Gemini,
`python -m hdi.ai_curate review`) instead of a person, and are labelled
**AI-verified, not reviewed by a human** everywhere they appear. How far that
label can be trusted is measured: run blind on the 84 human-reviewed rows, the
model agreed with the human curator on 84.5% of them (Cohen's kappa 0.67; when it
said "confirmed", the human agreed 91% of the time). See
`data/processed/ai_agreement.json` and docs/CURATION_GUIDE.md.

## Project Structure

- `data/reference/` — curated reference tables (herbs, drug classes, conditions,
  uses, tags, combination rules, aliases, red flags)
- `data/raw/` — raw, unmodified data pulled from external sources (PubMed
  abstracts, openFDA labels)
- `data/processed/` — extraction output, curation sheet, verified interactions
- `scripts/` — data collection scripts
- `hdi/` — extraction, curation, and the backend data/API layer
- `ml/` — condition-classifier dataset, training, evaluation and artifacts
- `docs/` — curation guide and backend API reference
- `tests/` — extraction, backend, reference-data, recommendation and classifier suites
- `notes/` — working notes and curation logs
- `web/` — the front end: the pair checker (home page), Q&A, browsing and topic lookup
- `benchmark/` — lexicon pipeline vs. pretrained transformer benchmark and results

## Setup

1. Create and activate a Python 3.11 virtual environment:
   ```
   python -m venv venv
   venv\Scripts\activate      # Windows
   source venv/bin/activate   # macOS/Linux
   ```
2. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in your NCBI API key and email.
4. Build the query database and serve the API:
   ```
   python -m hdi.seed
   python -m hdi.api
   ```
5. Run the tests:
   ```
   python -m unittest discover -s tests
   ```

## Data Sourcing

Literature data is retrieved from PubMed via NCBI E-utilities (using Biopython) and
requires an NCBI API key and a registered email address, configured through
environment variables (see `.env.example`).

Drug indication, contraindication and adverse-reaction data is retrieved from the
openFDA drug label API (`https://api.fda.gov/drug/label.json`), which needs no
key. Each row records the SPL `set_id` and effective date it was written from.
Provenance for everything else, including the rows deliberately left out, is in
[data/reference/DATA_NOTES.md](data/reference/DATA_NOTES.md).

## Pipeline

| Stage | Command | Output |
|---|---|---|
| Harvest abstracts | `python scripts/collect_abstracts.py [--resume]` | `data/raw/raw_abstracts.json` |
| Extract candidates | `python -m hdi.extract` | `data/processed/candidates.json` |
| Build curation sheet | `python -m hdi.curate` | `data/processed/curation_sheet.csv` |
| Ingest verdicts | `python -m hdi.curate ingest` | `data/processed/verified_interactions.json` |
| Fetch drug labels | `python scripts/fetch_drug_labels.py` | `data/raw/openfda_labels.json` |
| Harvest research papers | `python scripts/fetch_literature.py` | `data/literature/literature.json` |
| Validate reference files | `python -m hdi.validate_reference` | exits non-zero on a problem |
| Precision by trigger group | `python -m hdi.precision` | `data/processed/precision_by_trigger_group.json` |
| Transformer benchmark (optional) | `python benchmark/run_benchmark.py` | `benchmark/results/` |
| Build query database | `python -m hdi.seed` | `data/processed/hdi.db` |
| Serve the API | `python -m hdi.api` | `http://127.0.0.1:8000` |
| Serve the front end | `cd web && npm run dev` | `http://localhost:3000` |

Condition classifier (training only; the API does not need these):

| Stage | Command | Output |
|---|---|---|
| Install training deps | `python -m pip install -r requirements-ml.txt` | |
| Build the dataset | `python ml/make_dataset.py` | `ml/data/train.jsonl`, `test.jsonl` |
| Train and export | `python ml/train.py` | `ml/artifacts/condition_classifier.json` |
| Evaluate | `python ml/evaluate.py` | `ml/reports/eval.md`, confusion matrix |

`python -m hdi.curate` (without `ingest`) overwrites the curation sheet and discards
recorded verdicts — see [docs/CURATION_GUIDE.md](docs/CURATION_GUIDE.md).

## Backend API

A read-only JSON API serves medicine information and interaction checks:

```
python -m hdi.seed          # build the query database from the curated files
python -m hdi.api           # serve on http://127.0.0.1:8000
```

```
GET  /medicines/search?q=ashwagandha
GET  /medicines/{id}
GET  /medicines/{id}/interactions?category=allopathic
GET  /medicines/{id}/research                                    # PubMed papers + studied conditions
GET  /interactions/check?medicine_a=Garlic&medicine_b=Warfarin   # includes a `verdict` block
GET  /health-topics/lookup?topic=sugar
GET  /conditions
GET  /stats
POST /qa
POST /qa/ai                                                      # Gemini answer from PubMed papers
POST /recommend
```

Every pair check carries a `verdict` block: the verdict (`confirmed`,
`not_documented`, `uncertain`), who stands behind it (`human_verified`,
`curator_rejected`, `searched_no_finding`, ...), the PMIDs it rests on and the
PMIDs that were searched for the pair.

## Research papers and AI answers

Every medicine page lists **real research papers from PubMed** -- systematic
reviews and meta-analyses, clinical trials and the newest papers -- with title,
authors, journal, year, volume/pages, DOI, a free-full-text link where PubMed
has one, and the abstract's own conclusion, quoted. It also lists the
**conditions each medicine has been studied for**: MeSH disease headings that
the National Library of Medicine's indexers attached to human clinical papers
about it (and, for herbs, to animal studies, shown separately). Each condition
opens to the papers behind it. Being studied for a condition is not proof that
a medicine works for it, and the page says so.

The lists are harvested by `python scripts/fetch_literature.py` into
`data/literature/literature.json` (no key needed) and served by
`GET /medicines/{id}/research`.

**Ask a question** (`POST /qa/ai`) takes a question in English or Hindi and
answers in the same language. The server searches PubMed live, adds the stored
papers and any curator-verified record for the medicines named, and Google
Gemini writes the answer from those papers only, citing each claim by PMID.
Every citation is checked against the papers actually supplied; any other is
removed. Set `GEMINI_API_KEY` on the API service (never commit it). Gemini
refuses requests from some hosting regions (Render's Singapore among them),
so the AI route can be served by a copy of the API elsewhere: set
`NEXT_PUBLIC_AI_API_URL` on the web service to its URL. Details:
[docs/BACKEND_API.md](docs/BACKEND_API.md).

## Q&A layer (stored records only)

`POST /qa` answers a plain-words question ("does garlic interact with
warfarin?", "what interacts with metformin?") **only from stored records**.
Medicine names are matched against the reference tables, every answer names the
`record_id` it was built from and lists its PMIDs, and no generative model
writes any part of it. Questions asking what to take, or whether something is
safe, are flagged and the recommendation part is declined; a question no record
covers is declined rather than guessed.

Interaction checks are order-independent and resolve aliases, and they
distinguish a documented interaction from "no documented interaction found in
the available sources" from "insufficient evidence" — the middle one is never
reported as safety. Fields this project has no source for are returned as null
rather than filled in.

Full reference: [docs/BACKEND_API.md](docs/BACKEND_API.md).

## Topic lookup (convenience layer)

`POST /recommend` is a convenience layer over the same records, shown in the web
app as **Topic lookup**, after the pair checker. It takes a health topic
described in plain text (English or Hinglish) and lists which of the 45 herbs
and 18 drugs the reference tables record a use for, and which pairs among them
to check. It is not a recommender and the app says so on the page; the pair
check is the primary interface.

```
python -m hdi.seed
python -m hdi.api

curl -s -X POST http://127.0.0.1:8000/recommend \
  -H "Content-Type: application/json" \
  -d '{"text": "my sugar is high", "current_medicines": ["Glycomet"]}'
```

It is informational only and never a prescription. Red-flag text (chest pain,
trouble breathing, stroke signs, suicidal thoughts and others, in English and
Hinglish) short-circuits to an emergency response with no options listed. No
dose, no brand name and no safety claim appears in any response. Only pairs the
curated literature marks documented are labelled "Literature-verified";
everything derived from pharmacological tags is labelled "Mechanism-based caution
(not literature-verified)".

Conditions are identified by a classifier trained offline and exported to JSON,
which `hdi/classify.py` evaluates using the standard library — so serving still
needs no dependencies, no API key and no network access.

Full reference, including the real classifier metrics and what still needs expert
review: [docs/RECOMMEND_API.md](docs/RECOMMEND_API.md).

## Front end

A lookup interface over the API, in `web/`. The home page opens on the pair
checker; every answer shows its verdict, a confidence badge and its PubMed
citations. It holds no medical
content of its own: every medicine name, use, caution, interaction, count and
score it shows was read out of an API response, and its tests fail the build if
any of them is written into a source file.

Two terminals, because they are two services.

```
python -m hdi.seed          # once, or after changing a reference file
python -m hdi.api           # terminal 1: http://127.0.0.1:8000
```

```
cd web
npm install                 # once
npm run dev                 # terminal 2: http://localhost:3000
```

For a production build, `npm run build` then `npm run start`. The API reads
`HOST`, `PORT` and `ALLOWED_ORIGINS` from the environment; the front end reads
`NEXT_PUBLIC_API_URL`, which defaults to `http://127.0.0.1:8000`.

```
cd web
npm run lint          # ESLint
npm run typecheck     # tsc --noEmit
npm test              # unit tests
npm run build         # production build
npm run e2e           # end-to-end, against a running backend
```

The end-to-end suite drives a browser against the real API and the real
database; nothing is stubbed. Install its browser once with
`npx playwright install chromium`.

Structure, design tokens, environment variables, decisions and limitations:
[docs/FRONTEND.md](docs/FRONTEND.md). Deploying both services:
[docs/DEPLOY.md](docs/DEPLOY.md).

## Tests

```
python -m unittest tests.test_normalize tests.test_backend   # backend, ~1s
python -m unittest tests.test_recommend                      # /recommend, ~2s
python -m unittest tests.test_precision tests.test_qa_and_verdict  # evaluation, /qa, verdicts
python -m unittest discover -s tests                         # everything, ~20s
```

The full run loads the scispaCy NER model, so it is slower than the backend-only
run. The scikit-learn parity tests in `tests/test_classifier.py` skip cleanly if
`requirements-ml.txt` is not installed, since the API does not need it.

See [docs/PROJECT_SCOPE.md](docs/PROJECT_SCOPE.md) for curation rules and constraints
that apply to this project's data and any contributions.

## Data

The herb, drug, and interaction data in this repository is research-grade: it is
drawn and extracted from PubMed abstracts and drug labels and has **not** been
reviewed by a clinician. Every knowledge row reports `reviewed: false`, and
[docs/RECOMMEND_API.md](docs/RECOMMEND_API.md) lists what an expert must check
before any of it is used for real.

## Disclaimer

This project is for informational and research purposes only and is not medical
advice. Do not use it to make treatment decisions; consult a qualified healthcare
provider about any herb–drug interaction.
