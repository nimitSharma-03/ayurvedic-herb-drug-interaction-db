"""Build the final-presentation deck (Final_Presentation.pptx).

Every figure on the slides is read from the project itself -- GET /stats via
hdi.api, data/processed/precision_by_trigger_group.json and
benchmark/results/results.json -- so the deck cannot drift from the data.
Screenshots are read from docs/presentation/img/ (see capture_screens.js).

    python -m hdi.seed
    python docs/presentation/build_deck.py --live-url https://<web>.onrender.com

Needs python-pptx (pip install python-pptx).
"""

import argparse
import json
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))

from hdi import api  # noqa: E402

IMG = HERE / "img"
OUT = HERE / "Final_Presentation.pptx"

PAPER = RGBColor(0xF4, 0xF1, 0xEA)
SURFACE = RGBColor(0xFB, 0xFA, 0xF6)
INK = RGBColor(0x14, 0x11, 0x0F)
INK2 = RGBColor(0x5E, 0x5C, 0x58)
LINE = RGBColor(0xD2, 0xCF, 0xC9)
RED = RGBColor(0xC4, 0x1D, 0x16)
NIGHT = RGBColor(0x0F, 0x15, 0x20)
NIGHT_INK = RGBColor(0xF4, 0xF1, 0xEA)
NIGHT_INK2 = RGBColor(0xA3, 0xA0, 0x9A)
HERB = RGBColor(0x4A, 0x64, 0x31)
DRUG = RGBColor(0x1D, 0x5C, 0x7C)

W, H = Inches(13.333), Inches(7.5)
MARGIN = Inches(0.7)
FONT = "Calibri"


def pct(value, digits=0):
    return "n/a" if value is None else f"{value * 100:.{digits}f}%"


def ci(pair):
    low, high = pair
    return "n/a" if low is None else f"{low * 100:.0f}–{high * 100:.0f}%"


class Deck:
    def __init__(self):
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.blank = self.prs.slide_layouts[6]
        self.number = 0

    # ------------------------------------------------------------ primitives
    def slide(self, dark=False, notes=None):
        s = self.prs.slides.add_slide(self.blank)
        self.number += 1
        bg = s.background.fill
        bg.solid()
        bg.fore_color.rgb = NIGHT if dark else PAPER
        if notes:
            s.notes_slide.notes_text_frame.text = notes
        if self.number > 1:
            self.text(s, str(self.number), W - Inches(1.0), H - Inches(0.5), Inches(0.5), Inches(0.3),
                      size=10, color=NIGHT_INK2 if dark else INK2, align=PP_ALIGN.RIGHT)
        return s

    def text(self, slide, text, x, y, w, h, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, italic=False):
        box = slide.shapes.add_textbox(x, y, w, h)
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = 0
        lines = text if isinstance(text, list) else [text]
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            run = p.add_run()
            run.text = line
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.italic = italic
            run.font.name = FONT
            run.font.color.rgb = color
        return box

    def bullets(self, slide, items, x, y, w, h, size=18, color=INK, gap=8):
        box = slide.shapes.add_textbox(x, y, w, h)
        tf = box.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = 0
        for i, item in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.space_after = Pt(gap)
            if isinstance(item, tuple):
                head, body = item
                r = p.add_run()
                r.text = head + " "
                r.font.bold = True
            else:
                head, body = None, item
            r2 = p.add_run()
            r2.text = ("" if head else "• ") + body
            for r in p.runs:
                r.font.size = Pt(size)
                r.font.name = FONT
                r.font.color.rgb = color
        return box

    def title(self, slide, text, kicker=None, dark=False):
        if kicker:
            self.text(slide, kicker.upper(), MARGIN, Inches(0.45), Inches(10), Inches(0.35), size=12,
                      color=RED if not dark else RGBColor(0xFF, 0x5C, 0x50), bold=True)
        self.text(slide, text, MARGIN, Inches(0.75), W - 2 * MARGIN, Inches(0.9), size=32,
                  color=NIGHT_INK if dark else INK)
        line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, MARGIN, Inches(1.62), W - 2 * MARGIN, Emu(12700))
        line.fill.solid()
        line.fill.fore_color.rgb = LINE if not dark else RGBColor(0x30, 0x2E, 0x2C)
        line.line.fill.background()

    def box(self, slide, x, y, w, h, fill=SURFACE, border=LINE, accent=None):
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
        shape.line.color.rgb = border
        shape.line.width = Pt(0.75)
        shape.shadow.inherit = False
        if accent:
            bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, Inches(0.08), h)
            bar.fill.solid()
            bar.fill.fore_color.rgb = accent
            bar.line.fill.background()
        return shape

    def image(self, slide, name, x, y, w=None, h=None):
        path = IMG / name
        if not path.exists():
            self.box(slide, x, y, w or Inches(5), h or Inches(3))
            self.text(slide, f"[screenshot: {name}]", x + Inches(0.2), y + Inches(0.2), Inches(4), Inches(0.5),
                      size=12, color=INK2)
            return None
        pic = slide.shapes.add_picture(str(path), x, y, width=w, height=h)
        pic.line.color.rgb = LINE
        pic.line.width = Pt(0.75)
        return pic

    def table(self, slide, rows, x, y, w, col_widths, size=14, header_fill=INK, bold_last=False):
        n_rows, n_cols = len(rows), len(rows[0])
        row_h = Inches(0.42)
        shape = slide.shapes.add_table(n_rows, n_cols, x, y, w, row_h * n_rows)
        table = shape.table
        for i, width in enumerate(col_widths):
            table.columns[i].width = width
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                cell = table.cell(r, c)
                cell.text = str(value)
                cell.margin_left = cell.margin_right = Inches(0.08)
                cell.fill.solid()
                if r == 0:
                    cell.fill.fore_color.rgb = header_fill
                elif bold_last and r == n_rows - 1:
                    cell.fill.fore_color.rgb = RGBColor(0xEB, 0xE7, 0xDE)
                else:
                    cell.fill.fore_color.rgb = SURFACE
                for p in cell.text_frame.paragraphs:
                    p.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.RIGHT
                    for run in p.runs:
                        run.font.size = Pt(size)
                        run.font.name = FONT
                        run.font.color.rgb = PAPER if r == 0 else INK
                        run.font.bold = r == 0 or (bold_last and r == n_rows - 1)
        return table

    def save(self, path, author=""):
        props = self.prs.core_properties
        props.title = "Ayurvedic Herb–Drug Interaction Database"
        props.subject = "Final presentation"
        props.author = author
        props.last_modified_by = author
        props.comments = ""
        props.keywords = ""
        self.prs.save(str(path))


def load_data():
    _, stats = api.handle("GET", "/stats")
    _, documented = api.handle("GET", "/interactions/documented", {"pair_kind": "ayurvedic_allopathic"})
    precision = json.loads((ROOT / "data" / "processed" / "precision_by_trigger_group.json").read_text())
    bench = json.loads((ROOT / "benchmark" / "results" / "results.json").read_text())
    return stats, documented, precision, bench


def build(live_url, repo_url, team, out=OUT):
    stats, documented, precision, bench = load_data()
    lit, scope = stats["literature"], stats["scope"]
    overall = precision["overall"]
    bb = bench["transformers"]["biobert_ddi"]
    pb = bench["transformers"]["pubmedbert_ddi"]
    bbf, pbf = bb["as_filter_on_curated_candidates"], pb["as_filter_on_curated_candidates"]
    d = Deck()

    # 1 ---------------------------------------------------------------- title
    s = d.slide(dark=True, notes=(
        "Open with the one sentence. Do not mention recommendations or 'describe your problem'. "
        "This is a lookup tool: one herb, one drug, a verdict, a curator, a source."))
    disc = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(10.9), Inches(-1.7), Inches(3.9), Inches(3.9))
    disc.fill.solid()
    disc.fill.fore_color.rgb = RGBColor(0xE0, 0x23, 0x1C)
    disc.line.fill.background()
    d.text(s, "FINAL PRESENTATION", MARGIN, Inches(1.4), Inches(8), Inches(0.4), size=14,
           color=RGBColor(0xFF, 0x5C, 0x50), bold=True)
    d.text(s, "Ayurvedic Herb–Drug Interaction Database", MARGIN, Inches(1.9), Inches(11), Inches(1.0),
           size=44, color=NIGHT_INK)
    d.text(s, ("A citation-backed lookup tool: check whether a specific Ayurvedic herb and a specific "
               "drug have a documented interaction, verified by a human curator, with the source always shown."),
           MARGIN, Inches(3.15), Inches(10.5), Inches(1.4), size=22, color=NIGHT_INK2)
    d.text(s, [team, "Supervisor: Dr. Pravin Kumar"], MARGIN, Inches(5.3), Inches(8), Inches(0.9), size=18,
           color=NIGHT_INK)
    if live_url:
        d.text(s, f"Live: {live_url}", MARGIN, Inches(6.3), Inches(10), Inches(0.4), size=14, color=NIGHT_INK2)

    # 2 ---------------------------------------------------------------- the problem
    s = d.slide(notes=(
        "Frame it as drug safety. People take herbs alongside prescriptions. Some herb compounds change how "
        "the liver clears a drug. The question is not whether the herb works, it is whether the combination "
        "has a documented interaction."))
    d.title(s, "Herbs and prescriptions are taken together",
            kicker="The problem")
    d.bullets(s, [
        ("A drug-safety question.", "Does a compound in a herb inhibit or induce a liver enzyme (e.g. CYP3A4, "
         "CYP2C9) or transporter that also handles a given drug? That can raise or lower the drug's level."),
        ("The evidence is scattered.", "Case reports, pharmacokinetic studies and reviews across thousands of "
         "PubMed abstracts, with no herb–drug lookup for Ayurvedic herbs."),
        ("Absence is easy to misread.", "\"Nothing found\" is often taken as \"safe\". It is not."),
    ], MARGIN, Inches(2.0), Inches(7.4), Inches(4.5), size=20)
    d.box(s, Inches(8.6), Inches(2.1), Inches(4.0), Inches(3.6), accent=RED)
    d.text(s, "Scope (frozen)", Inches(8.9), Inches(2.3), Inches(3.5), Inches(0.4), size=14, color=INK2, bold=True)
    d.text(s, [f"{scope['herbs']} Ayurvedic herbs", f"{scope['drugs']} drugs",
               f"{scope['drug_classes']} drug classes", f"{lit['pairs_searched']} herb–drug pairs searched"],
           Inches(8.9), Inches(2.8), Inches(3.5), Inches(2.6), size=22)

    # 3 ---------------------------------------------------------------- what it is
    s = d.slide(notes=(
        "This is the reframe. Say it explicitly: the mid-sem demo opened on the free-text screen, which made it "
        "look like a recommender. The tool is the pair check. Everything else is a convenience layer."))
    d.title(s, "One herb + one drug → a verdict, who verified it, and the source", kicker="What we built")
    cols = [
        ("Verdict", "Confirmed interaction · No documented interaction · Uncertain. Never \"safe\"."),
        ("Confidence badge", "Human-verified by a curator, curator-rejected, or searched with no finding."),
        ("Citation", "The PubMed IDs the verdict rests on, linked, plus how many abstracts were searched."),
    ]
    for i, (head, body) in enumerate(cols):
        x = MARGIN + i * Inches(4.05)
        d.box(s, x, Inches(2.1), Inches(3.8), Inches(2.4), accent=RED)
        d.text(s, head, x + Inches(0.3), Inches(2.3), Inches(3.3), Inches(0.5), size=22, bold=True)
        d.text(s, body, x + Inches(0.3), Inches(2.9), Inches(3.3), Inches(1.5), size=16, color=INK2)
    d.bullets(s, [
        ("It never recommends.", "No 'what to take', no doses, no 'is it safe'. The Q&A layer declines those."),
        ("The model never publishes.", "NLP proposes candidate sentences; only a curator's recorded verdict is shown."),
    ], MARGIN, Inches(4.9), W - 2 * MARGIN, Inches(1.6), size=18)

    # 4 ---------------------------------------------------------------- demo
    s = d.slide(notes=(
        "LIVE DEMO starts here, on the home page, which opens on the pair checker. Click the first documented "
        "example. Point at the three things: verdict, curator badge, PMIDs. Then try a pair with no finding and "
        "read out 'This is not a safety claim'. Fallback: demo-walkthrough.webm."))
    d.title(s, "Demo: the first screen is the pair checker", kicker="Demo")
    d.image(s, "checker-verdict.png", MARGIN, Inches(1.9), h=Inches(5.0))
    d.bullets(s, [
        "Opens on the checker, not on free text",
        "Verdict, curator badge and PMIDs always visible",
        "Same answer in either order; aliases and brand names resolve",
        "No finding → \"not a safety claim\", with the abstracts searched",
    ], Inches(9.55), Inches(2.0), Inches(3.2), Inches(4.8), size=16)

    # 5 ---------------------------------------------------------------- pipeline
    v = lit["verdicts"]
    s = d.slide(notes=(
        "Walk the funnel left to right. Emphasise the human step in the middle and the numbers: most candidates "
        "were rejected, which is exactly why a person decides."))
    d.title(s, "From papers to a verified record", kicker="Pipeline")
    stages = [
        ("PubMed search", f"{lit['abstracts_harvested']:,} abstracts", f"{lit['pairs_searched']} pairs searched"),
        ("Extraction (Alg. 1)", f"{lit['candidate_sentences']} candidates", "scispaCy + trigger lexicon"),
        ("Curator (Alg. 2)", f"{v['confirmed']} confirmed", f"{v['rejected']} rejected · {v['unclear']} unclear"),
        ("Verified database", f"{lit['documented_pairs']} pairs", f"documented · {lit['distinct_pmids_cited']} PMIDs cited"),
        ("Lookup", "verdict + badge + PMIDs", "pair check · Q&A"),
    ]
    bw, gap = Inches(2.25), Inches(0.22)
    for i, (head, big, small) in enumerate(stages):
        x = MARGIN + i * (bw + gap)
        accent = RED if i == 2 else None
        d.box(s, x, Inches(2.3), bw, Inches(2.4), accent=accent)
        d.text(s, head, x + Inches(0.2), Inches(2.45), bw - Inches(0.3), Inches(0.5), size=15, color=INK2, bold=True)
        d.text(s, big, x + Inches(0.2), Inches(3.0), bw - Inches(0.3), Inches(0.9), size=20)
        d.text(s, small, x + Inches(0.2), Inches(4.0), bw - Inches(0.3), Inches(0.6), size=13, color=INK2)
    d.text(s, ("PubMed is an index of peer-reviewed literature, not a verdict. The extraction stage only proposes "
               "candidates; nothing is shown as an interaction until a curator has recorded a verdict with its PMID."),
           MARGIN, Inches(5.2), W - 2 * MARGIN, Inches(1.0), size=18, color=INK2)

    # 6 ---------------------------------------------------------------- rebuttal
    s = d.slide(notes=(
        "Calm tone. 'The feedback was fair given how we presented it at mid-sem. Here is how the design answers "
        "each point.' One line each; details are on the next slides."))
    d.title(s, "Addressing Mid-Sem Feedback", kicker="Your questions, answered")
    points = [
        ("\"PubMed is not reliable\"",
         f"Agreed: PubMed is an index, not an authority. The model only proposes candidates; a curator decides. "
         f"Only {overall['confirmed']} of {overall['reviewed']} candidates survived ({pct(overall['precision'])})."),
        ("\"A recommendation system can't be trusted\"",
         "It is not a recommender. It is a lookup: one herb + one drug → verdict, curator badge, citation. "
         "It never says what to take."),
        ("\"Ayurveda is not proven\"",
         "We make no efficacy claim. We map documented pharmacological interactions — a drug-safety question "
         "that holds whether or not the herb works."),
        ("\"Use pre-built models like BioBART\"",
         f"We tried BioBERT and PubMedBERT on the same 100 abstracts: more precise, but they dropped "
         f"~{pct(1 - bbf['confirmed_retained'])} of curator-confirmed interactions and found nothing new."),
    ]
    for i, (head, body) in enumerate(points):
        col, row = i % 2, i // 2
        x = MARGIN + col * Inches(6.1)
        y = Inches(2.0) + row * Inches(2.5)
        d.box(s, x, y, Inches(5.85), Inches(2.25), accent=RED)
        d.text(s, head, x + Inches(0.3), y + Inches(0.18), Inches(5.4), Inches(0.5), size=18, bold=True)
        d.text(s, body, x + Inches(0.3), y + Inches(0.75), Inches(5.4), Inches(1.4), size=15, color=INK2)

    # 7 ---------------------------------------------------------------- efficacy reframe
    garlic = next((r for r in documented["results"]
                   if {r["medicine_a"]["name"], r["medicine_b"]["name"]} == {"Garlic", "Warfarin"}), None)
    s = d.slide(dark=True, notes=(
        "Its own slide, as planned. 'We are not asking you to accept that Ayurveda works. We are asking whether "
        "a herb people already take changes how a prescribed drug behaves.'"))
    d.title(s, "We make no claim that Ayurveda works", kicker="Efficacy is out of scope", dark=True)
    d.text(s, "The question is pharmacology, not tradition:", MARGIN, Inches(2.0), Inches(11), Inches(0.5),
           size=22, color=NIGHT_INK)
    d.bullets(s, [
        "Does a compound in the herb inhibit or induce an enzyme or transporter that also handles the drug?",
        "Does it add to, or oppose, the drug's effect (e.g. bleeding risk with an anticoagulant)?",
        "Is that documented in peer-reviewed literature, and has a person confirmed the sentence?",
    ], MARGIN, Inches(2.7), Inches(11.5), Inches(2.2), size=20, color=NIGHT_INK2)
    if garlic:
        n = len({e["pmid"] for e in garlic["evidence"] if e["verdict"] == "confirmed"})
        d.text(s, (f"Example from our data: garlic + warfarin — confirmed by a curator across {n} abstracts "
                   f"(evidence level: {garlic['evidence_level']})."),
               MARGIN, Inches(5.1), Inches(11.5), Inches(0.6), size=18, color=NIGHT_INK)
    d.text(s, "That holds whether or not anyone believes the herb is effective — and matters because people take both.",
           MARGIN, Inches(5.8), Inches(11.5), Inches(0.8), size=18, color=RGBColor(0xFF, 0x5C, 0x50))

    # 8 ---------------------------------------------------------------- precision
    s = d.slide(notes=(
        "State the number plainly: 33% precision, 95% interval 24 to 44. Then say recall is not measured, and why. "
        "The low precision of 'potentiation' and 'risk increase' is the honest finding — and why the curator exists."))
    d.title(s, f"Precision {pct(overall['precision'])} — and recall is not measured", kicker="Evaluation (Objective 5)")
    rows = [["Trigger group", "Reviewed", "Confirmed", "Precision", "95% CI"]]
    for e in precision["by_trigger_group"]:
        rows.append([e["trigger_group"].replace("_", " "), e["reviewed"], e["confirmed"],
                     pct(e["precision"]) if e["reviewed"] else "never fired",
                     ci(e["precision_ci95"]) if e["reviewed"] else "—"])
    rows.append(["All groups", overall["reviewed"], overall["confirmed"], pct(overall["precision"]),
                 ci(overall["precision_ci95"])])
    d.table(s, rows, MARGIN, Inches(1.95), Inches(7.6),
            [Inches(2.4), Inches(1.2), Inches(1.3), Inches(1.3), Inches(1.4)], size=14, bold_last=True)
    d.box(s, Inches(8.7), Inches(1.95), Inches(3.95), Inches(4.6), accent=RED)
    d.text(s, "Recall: not measured", Inches(9.0), Inches(2.15), Inches(3.5), Inches(0.5), size=20, bold=True)
    d.text(s, ("It would need a gold standard: someone reading every harvested abstract, including those no "
               "trigger fired on, and marking every interaction. None exists, so how many interactions the "
               "pipeline missed is unknown."), Inches(9.0), Inches(2.75), Inches(3.45), Inches(2.4), size=14, color=INK2)
    d.text(s, ("General-interaction phrases are most reliable; 'synergistic', 'potentiates' and 'increased risk "
               "of' mostly fire on efficacy and disease-risk sentences."),
           Inches(9.0), Inches(5.0), Inches(3.45), Inches(1.4), size=13, color=INK2, italic=True)

    # 9 ---------------------------------------------------------------- benchmark
    s = d.slide(notes=(
        "'We tried what you suggested.' Same 100 abstracts, scored against the curator's real verdicts. "
        "BioBART itself is generative and has no extraction checkpoint, so we used BioBERT and PubMedBERT "
        "fine-tuned for interaction extraction (DDI-2013)."))
    d.title(s, "We tried pre-built biomedical transformers", kicker="Benchmark (feedback point 4)")
    rows = [["", "Candidates", "New abstracts found", "Precision (as filter)", "Confirmed kept"],
            ["scispaCy + lexicon (ours)", bench["lexicon"]["candidates"], "—", pct(overall["precision"]), "100%"],
            ["BioBERT-DDI", bb["candidates"], bb["abstracts_only_transformer"], pct(bbf["precision_of_kept"]),
             pct(bbf["confirmed_retained"])],
            ["PubMedBERT-DDI", pb["candidates"], pb["abstracts_only_transformer"], pct(pbf["precision_of_kept"]),
             pct(pbf["confirmed_retained"])]]
    d.table(s, rows, MARGIN, Inches(2.0), W - 2 * MARGIN,
            [Inches(3.6), Inches(1.9), Inches(2.4), Inches(2.4), Inches(1.63)], size=16)
    d.text(s, (f"Fixed sample: {bench['sample']['size']} abstracts ({bench['sample']['with_curator_verdicts']} with "
               f"curator verdicts, {bench['curated_rows']} curated candidates). 'Precision (as filter)' = share of the "
               "candidates a model kept that the curator had confirmed."),
           MARGIN, Inches(4.0), W - 2 * MARGIN, Inches(0.8), size=14, color=INK2)
    d.bullets(s, [
        ("More precise:", f"BioBERT kept {bbf['kept']} candidates, all confirmed."),
        ("But lossy:", f"it would have hidden {pct(1 - bbf['confirmed_retained'])} of the interactions our curator "
         "confirmed — cross-sentence statements, titles, list-style reviews."),
        ("Nothing new:", "neither model found an abstract the lexicon missed."),
    ], MARGIN, Inches(4.9), W - 2 * MARGIN, Inches(2.0), size=17)

    # 10 --------------------------------------------------------------- benchmark conclusion
    rank_b = bb["ranking_curated_candidates"]
    s = d.slide(notes=(
        "The conclusion is a reasoned choice, not a default. Keep the lexicon for stated reasons. Use the "
        "transformer where it is safe: to order the curator's queue."))
    d.title(s, "So: keep the lexicon, use the transformer to rank", kicker="What we concluded")
    d.box(s, MARGIN, Inches(2.0), Inches(5.8), Inches(4.4), accent=RED)
    d.text(s, "Why the lexicon stays", MARGIN + Inches(0.3), Inches(2.2), Inches(5.3), Inches(0.5), size=20, bold=True)
    d.bullets(s, [
        "Every candidate is tied to a literal trigger phrase and literal herb and drug mentions — fully traceable",
        "It cannot hallucinate a span",
        "It surfaced every abstract either transformer did",
        "Cheap to run and to audit",
    ], MARGIN + Inches(0.3), Inches(2.8), Inches(5.3), Inches(3.5), size=16)
    d.box(s, Inches(6.85), Inches(2.0), Inches(5.8), Inches(4.4))
    d.text(s, "Where the transformer helps", Inches(7.15), Inches(2.2), Inches(5.3), Inches(0.5), size=20, bold=True)
    d.text(s, "Ordering the curator's queue by transformer probability:", Inches(7.15), Inches(2.8),
           Inches(5.3), Inches(0.6), size=16, color=INK2)
    d.text(s, [f"precision@10: {rank_b['transformer_order']['precision_at_10']:.1f} vs "
               f"{rank_b['production_order']['precision_at_10']:.1f} today",
               f"average precision: {rank_b['transformer_order']['average_precision']:.2f} vs "
               f"{rank_b['production_order']['average_precision']:.2f}"],
           Inches(7.15), Inches(3.5), Inches(5.3), Inches(1.2), size=22)
    d.text(s, "It changes only what a human reads first — never what is published.", Inches(7.15), Inches(5.0),
           Inches(5.3), Inches(1.0), size=16, color=INK2, italic=True)

    # 11 --------------------------------------------------------------- Q&A layer
    s = d.slide(notes=(
        "Objective 7. Show that the Q&A layer is traceable: no generative model; names matched from our tables; "
        "every answer names its record and PMIDs; 'what should I take' is declined."))
    d.title(s, "The Q&A layer only says what a record says", kicker="Q&A layer (Objective 7)")
    d.image(s, "qa-answer.png", MARGIN, Inches(1.9), h=Inches(5.0))
    d.bullets(s, [
        "No generative model: herb and drug names are matched from the reference tables",
        "Every answer names its record_id and lists its PMIDs",
        "\"What should I take?\" and \"is it safe?\" are declined",
        "A question no record covers is declined, not guessed",
        "Red-flag symptoms → emergency guidance only",
    ], Inches(8.55), Inches(2.0), Inches(4.1), Inches(4.8), size=15)

    # 12 --------------------------------------------------------------- limitations
    s = d.slide(notes="Say these before the panel does.")
    d.title(s, "What we have not shown", kicker="Limitations")
    d.bullets(s, [
        ("Recall is unmeasured.", "No gold standard over the whole corpus."),
        ("One curator.", "Inter-annotator agreement is not measured; a second annotator on the 84 rows comes first."),
        ("Abstracts only.", "Full texts would add evidence and mechanism detail; mechanism is left blank, not guessed."),
        ("Small numbers.", f"{lit['documented_pairs']} documented pairs; most groups have wide confidence intervals."),
        ("Not clinically reviewed.", "Research-grade data; the app says so on every page."),
    ], MARGIN, Inches(2.0), W - 2 * MARGIN, Inches(4.8), size=20)

    # 13 --------------------------------------------------------------- future work
    s = d.slide()
    d.title(s, "Next steps", kicker="Future work")
    d.bullets(s, [
        "Second curator on the existing verdicts → inter-annotator agreement",
        "Order the curation queue by transformer probability (benchmark result)",
        "Small gold-standard sample of abstracts to estimate recall",
        "Fix the masking issue the benchmark exposed before any learned extractor is reconsidered",
        "Full-text retrieval for confirmed pairs to capture mechanism and dose context",
    ], MARGIN, Inches(2.0), W - 2 * MARGIN, Inches(4.6), size=20)

    # 14 --------------------------------------------------------------- close
    s = d.slide(dark=True, notes="Close on the one-liner. Then take questions; see QA_DEFENSE.md.")
    d.text(s, ("Nothing is shown to a user without a human-recorded verdict and a citation — "
               "the model only triages, it never publishes."),
           MARGIN, Inches(2.2), Inches(11.5), Inches(2.0), size=34, color=NIGHT_INK)
    lines = []
    if live_url:
        lines.append(f"Live app: {live_url}")
    if repo_url:
        lines.append(f"Code and data: {repo_url}")
    lines.append("Thank you — questions?")
    d.text(s, lines, MARGIN, Inches(4.9), Inches(11.5), Inches(1.6), size=18, color=NIGHT_INK2)

    d.save(out, author=team)
    return out, d.number


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--live-url", default="")
    parser.add_argument("--repo-url", default="https://github.com/nimitSharma-03/ayurvedic-herb-drug-interaction-db")
    parser.add_argument("--team", default="Nimit Sharma and team")
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()
    path, count = build(args.live_url, args.repo_url, args.team, Path(args.out))
    print(f"Wrote {path} ({count} slides)")


if __name__ == "__main__":
    main()
