# Final presentation (5 Dec)

The response to the mid-sem review, as the action plan laid it out. The core
fix is **framing**: the project is a citation-backed lookup tool, not a
recommendation assistant.

| File | What it is |
|---|---|
| [Final_Presentation.pptx](Final_Presentation.pptx) | The 14-slide deck, with speaker notes. Opens on the lookup-tool framing; slide 6 is **Addressing Mid-Sem Feedback**; slide 7 is the Ayurveda-efficacy reframe; slides 8–10 are the precision figure and the benchmark. |
| [Final_Presentation.pdf](Final_Presentation.pdf) | PDF backup of the deck, for printing or if PowerPoint is unavailable. |
| [QA_DEFENSE.md](QA_DEFENSE.md) | One-line answers to the four mid-sem questions, the evidence behind each, and likely follow-ups. Everyone should know these without a slide. |
| [demo-walkthrough.webm](demo-walkthrough.webm) | Fallback screen recording of the live demo, in case the deployment is asleep or down. |
| [build_deck.py](build_deck.py) | Rebuilds the deck. Every number is read from the API and the result files, so re-curation or a re-run updates the slides. |
| [capture_screens.js](capture_screens.js), [record_demo.js](record_demo.js) | Re-capture the deck screenshots and the fallback recording from a running app. |

```
python -m hdi.seed
python docs/presentation/build_deck.py --live-url https://<web-service>.onrender.com
```

## Demo script (≈3 minutes)

1. Open the live site. **The first screen is the pair checker** — say so.
2. Click the first documented example. Point at the three things on the
   verdict card: the **verdict**, the **"Human-verified by a curator"** badge and
   the **PMIDs** (click one to show it opens PubMed).
3. Pick a herb and a drug with no finding (e.g. Ashwagandha + Aspirin). Read out
   "This is not a safety claim" and the number of abstracts searched.
4. Press swap: "Same answer in either order."
5. **Ask a question**: click an example. Show the record id and PMIDs on the
   answer. Then type "What should I take for a headache?" and show it is declined.
6. **How it works** → scroll to *How often the pipeline is right* (precision by
   trigger group, recall not measured) and *Why not a pretrained transformer?*

Free-plan services sleep after ~15 minutes. **Open the site 2–3 minutes before
the talk** so it is awake; if it is not, play the recording.

## Checklist before walking in

- [x] Opening pitch describes a verified lookup tool, not a recommendation/diagnostic assistant (slides 1, 3; home page headline)
- [x] Demo opens on the pair-checker screen, citation and confidence badge visible (home page = checker; verdict card)
- [x] Rebuttal slide addresses all four mid-sem points directly and calmly (slide 6, plus slide 7 for efficacy)
- [x] BioBART/BioBERT benchmark result is ready to state (slides 9–10, benchmark/BENCHMARK.md)
- [x] Precision-by-trigger-group figure is ready, with recall explicitly stated as unmeasured (slide 8, docs/EVALUATION.md, How it works page)
- [ ] Every team member can answer all four reviewer questions unprompted (rehearse with QA_DEFENSE.md — a team task)
- [x] Fallback screen-recording of the demo exists (demo-walkthrough.webm)
- [x] Exported backups: Final_Presentation.pdf alongside the .pptx
- [ ] Full team dry run, with someone playing the panel (2–3 Dec — a team task)
- [ ] Wake the live site 2–3 minutes before the talk

The benchmark spot-check notes (benchmark/results/spot_check.csv) were written
during the benchmark run; a team curator should confirm them before they are
quoted.
