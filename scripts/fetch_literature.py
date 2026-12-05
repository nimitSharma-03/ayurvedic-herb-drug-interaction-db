"""Harvest real research papers, and the conditions they study, for every medicine.

    python scripts/fetch_literature.py            # all 63 medicines
    python scripts/fetch_literature.py --only herb-aloe-vera drug-amlodipine

Everything written here comes straight from the National Library of Medicine:

  * PubMed (NCBI E-utilities esearch + efetch) for every paper: its PMID,
    title, authors, journal, year, volume, issue, pages, DOI, PMC id,
    publication types and the abstract's own conclusion, copied verbatim.
  * The MeSH vocabulary (id.nlm.nih.gov SPARQL) for which MeSH headings are
    diseases (tree C, plus F03 mental disorders).

Nothing is generated or paraphrased. A "condition studied" is a MeSH disease
heading that NLM's indexers attached to a human clinical paper about the
medicine with the qualifier "drug therapy", "therapy", "prevention & control"
or "diet therapy" -- i.e. the paper studies the medicine for treating or
preventing that condition. For herbs, the same rule applied to animal studies
is kept separately, as lab and animal evidence. Being studied for a condition
is not proof that the medicine works for it; the page says so.

Output: data/literature/literature.json, read by hdi/literature.py.
No API key is needed. NCBI_API_KEY, if set, raises the rate limit.
"""

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "data" / "literature" / "literature.json"
HERBS_CSV = ROOT / "data" / "reference" / "herbs.csv"
DRUG_CLASSES_CSV = ROOT / "data" / "reference" / "drug_classes.csv"

MESH_SPARQL = "https://id.nlm.nih.gov/mesh/sparql"

# Search terms. Botanical names and their accepted synonyms, plus the English
# common name where it is unambiguous in the literature. Hindi/Sanskrit names
# that are also ordinary words ("Vasa", "Bach", "Arjun") are left out because
# they pull in unrelated papers.
HERB_TERMS = {
    "Ashwagandha": ["Withania somnifera", "ashwagandha"],
    "Turmeric": ["Curcuma longa", "turmeric"],
    "Brahmi": ["Bacopa monnieri", "Bacopa monniera", "brahmi"],
    "Guggul": ["Commiphora wightii", "Commiphora mukul", "guggul", "guggulu"],
    "Licorice": ["Glycyrrhiza glabra", "licorice", "liquorice"],
    "Tulsi": ["Ocimum tenuiflorum", "Ocimum sanctum", "holy basil", "tulsi"],
    "Neem": ["Azadirachta indica", "neem"],
    "Amla": ["Phyllanthus emblica", "Emblica officinalis", "amla", "Indian gooseberry"],
    "Haritaki": ["Terminalia chebula", "haritaki"],
    "Bibhitaki": ["Terminalia bellirica", "Terminalia bellerica"],
    "Shatavari": ["Asparagus racemosus", "shatavari"],
    "Arjuna": ["Terminalia arjuna"],
    "Ginger": ["Zingiber officinale", "ginger"],
    "Garlic": ["Allium sativum", "garlic"],
    "Fenugreek": ["Trigonella foenum-graecum", "fenugreek"],
    "Karela": ["Momordica charantia", "bitter melon", "bitter gourd"],
    "Gymnema": ["Gymnema sylvestre"],
    "Giloy": ["Tinospora cordifolia", "guduchi", "giloy"],
    "Shankhpushpi": ["Convolvulus pluricaulis", "Convolvulus prostratus", "shankhpushpi"],
    "Punarnava": ["Boerhavia diffusa", "punarnava"],
    "Pippali": ["Piper longum", "long pepper"],
    "Black pepper": ["Piper nigrum", "black pepper"],
    "Boswellia": ["Boswellia serrata", "boswellia", "Indian frankincense"],
    "Cinnamon": ["Cinnamomum verum", "Cinnamomum zeylanicum", "cinnamon"],
    "Moringa": ["Moringa oleifera", "moringa"],
    "Aloe vera": ["Aloe vera", "Aloe barbadensis"],
    "Senna": ["Senna alexandrina", "Cassia angustifolia", "senna"],
    "Psyllium": ["Plantago ovata", "psyllium", "ispaghula"],
    "Kalmegh": ["Andrographis paniculata", "andrographis"],
    "Sarpagandha": ["Rauvolfia serpentina", "Rauwolfia serpentina"],
    "Vasaka": ["Justicia adhatoda", "Adhatoda vasica"],
    "Jatamansi": ["Nardostachys jatamansi"],
    "Bhumi Amla": ["Phyllanthus niruri", "Phyllanthus amarus"],
    "Manjistha": ["Rubia cordifolia"],
    "Ashoka": ["Saraca asoca", "Saraca indica"],
    "Vidanga": ["Embelia ribes"],
    "Kutki": ["Picrorhiza kurroa", "Picrorrhiza kurroa"],
    "Bhringraj": ["Eclipta prostrata", "Eclipta alba"],
    "Vacha": ["Acorus calamus"],
    "Kantakari": ["Solanum virginianum", "Solanum xanthocarpum", "Solanum surattense"],
    "Kapikacchu": ["Mucuna pruriens", "velvet bean"],
    "Daruharidra": ["Berberis aristata", "daruharidra"],
    "Mandukaparni": ["Centella asiatica", "gotu kola"],
    "Gokshura": ["Tribulus terrestris", "gokshura"],
    "Kalonji": ["Nigella sativa", "black seed oil", "black cumin seed"],
}

# Drugs are searched by their MeSH heading restricted to therapeutic use, so the
# list is about the drug as a treatment rather than every paper that mentions it.
DRUG_MESH = {
    "Warfarin": "Warfarin",
    "Heparin": "Heparin",
    "Aspirin": "Aspirin",
    "Clopidogrel": "Clopidogrel",
    "Metformin": "Metformin",
    "Glimepiride": None,  # a MeSH supplementary concept, not a descriptor: searched by name
    "Insulin": "Insulin",
    "Pioglitazone": "Pioglitazone",
    "Digoxin": "Digoxin",
    "Atenolol": "Atenolol",
    "Metoprolol": "Metoprolol",
    "Amlodipine": "Amlodipine",
    "Losartan": "Losartan",
    "Rivaroxaban": "Rivaroxaban",
    "Apixaban": None,  # a MeSH supplementary concept, not a descriptor: searched by name
    "Sitagliptin": "Sitagliptin Phosphate",
    "Gliclazide": "Gliclazide",
    "Atorvastatin": "Atorvastatin",
}

FILTER_META = '(systematic review[pt] OR meta-analysis[pt])'
FILTER_TRIALS = '(randomized controlled trial[pt] OR clinical trial[pt])'
FILTER_CLINICAL = (
    'humans[mh] AND (randomized controlled trial[pt] OR clinical trial[pt] OR '
    'meta-analysis[pt] OR systematic review[pt] OR observational study[pt] OR '
    'comparative study[pt])'
)

FILTER_PRECLINICAL = 'animals[mh] NOT humans[mh]'

TREATMENT_QUALIFIERS = {"drug therapy", "therapy", "prevention & control", "diet therapy"}

# Headings that are diseases in the tree but say nothing about what a medicine
# was studied for (a study population, not a target).
SKIP_DISEASE_UIS = {
    "D064420",  # Drug-Related Side Effects and Adverse Reactions
}

N_META = 6
N_TRIALS = 8
N_RECENT = 5
N_CLINICAL_POOL = 200
MIN_PAPERS_PER_CONDITION = 1
MAX_PAPERS_PER_CONDITION = 6
MAX_CONDITIONS = 25

sys.path.insert(0, str(ROOT))
from hdi import pubmed  # noqa: E402 -- the shared, standard-library PubMed client

_get = lambda url, params, data=None: pubmed.request(  # noqa: E731
    url, params, post=bool(data), timeout=60, attempts=4
)
esearch = lambda term, retmax, sort="relevance": pubmed.esearch(term, retmax, sort, timeout=60)  # noqa: E731
efetch = pubmed.efetch
strip_for_storage = pubmed.for_storage


def disease_tree_lookup(uis):
    """{descriptor UI: [tree numbers]} from the MeSH SPARQL endpoint."""
    trees = {}
    uis = sorted(set(uis))
    for start in range(0, len(uis), 150):
        chunk = uis[start:start + 150]
        values = " ".join(f"mesh:{ui}" for ui in chunk)
        query = (
            "PREFIX meshv: <http://id.nlm.nih.gov/mesh/vocab#> "
            "PREFIX mesh: <http://id.nlm.nih.gov/mesh/> "
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> "
            f"SELECT ?d ?tn WHERE {{ VALUES ?d {{ {values} }} ?d meshv:treeNumber ?t . ?t rdfs:label ?tn }}"
        )
        raw = _get(MESH_SPARQL, {"query": query, "format": "JSON", "limit": 10000})
        for row in json.loads(raw)["results"]["bindings"]:
            ui = row["d"]["value"].rsplit("/", 1)[-1]
            trees.setdefault(ui, []).append(row["tn"]["value"])
    return trees


def is_disease(tree_numbers):
    return any(t.startswith("C") or t.startswith("F03") for t in tree_numbers)


def load_medicines():
    medicines = []
    with open(HERBS_CSV, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            name = row["herb_name"].strip()
            medicines.append({
                "id": "herb-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
                "name": name,
                "kind": "herb",
                "terms": HERB_TERMS[name],
            })
    with open(DRUG_CLASSES_CSV, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            for drug in row["example_drugs"].split(";"):
                drug = drug.strip()
                medicines.append({
                    "id": "drug-" + re.sub(r"[^a-z0-9]+", "-", drug.lower()).strip("-"),
                    "name": drug,
                    "kind": "drug",
                    "mesh": DRUG_MESH[drug],
                })
    return medicines


def base_query(medicine):
    """Every paper that mentions the medicine (title/abstract, or MeSH for a drug)."""
    if medicine["kind"] == "herb":
        return "(" + " OR ".join(f'"{t}"[tiab]' for t in medicine["terms"]) + ")"
    if medicine["mesh"] is None:
        return f'("{medicine["name"]}"[tiab])'
    return f'("{medicine["mesh"]}/therapeutic use"[mh])'


def focused_query(medicine):
    """Papers that are *about* the medicine: named in the title, or a major MeSH topic.

    Used for every list shown and for the conditions, so a paper that only
    mentions the herb in passing (a review of forty plants) does not make a
    condition appear against it.
    """
    if medicine["kind"] == "herb":
        return "(" + " OR ".join(f'"{t}"[ti]' for t in medicine["terms"]) + ")"
    if medicine["mesh"] is None:
        return f'("{medicine["name"]}"[ti])'
    return f'("{medicine["mesh"]}/therapeutic use"[majr])'


def harvest(medicine, papers, tree_cache):
    query = base_query(medicine)
    focus = focused_query(medicine)
    print(f"{medicine['id']}: {focus}")
    total, _ = esearch(query, 0)
    focus_total, _ = esearch(focus, 0)
    meta_count, meta_ids = esearch(f"{focus} AND {FILTER_META}", N_META)
    trial_count, trial_ids = esearch(f"{focus} AND {FILTER_TRIALS}", N_TRIALS)
    _, recent_ids = esearch(focus, N_RECENT, sort="pub_date")
    clinical_count, clinical_ids = esearch(f"{focus} AND {FILTER_CLINICAL}", N_CLINICAL_POOL)

    preclinical_count, preclinical_ids = 0, []
    if medicine["kind"] == "herb":
        preclinical_count, preclinical_ids = esearch(
            f"{focus} AND {FILTER_PRECLINICAL}", N_CLINICAL_POOL
        )

    shown = list(dict.fromkeys(meta_ids + trial_ids + recent_ids))
    pool = list(dict.fromkeys(clinical_ids + preclinical_ids + shown))
    fetched = {}
    for start in range(0, len(pool), 100):
        for paper in efetch(pool[start:start + 100]):
            fetched[paper["pmid"]] = paper

    # Which MeSH headings in the pool are diseases.
    unknown = {m["ui"] for p in fetched.values() for m in p["mesh"] if m["ui"] not in tree_cache}
    if unknown:
        tree_cache.update({ui: [] for ui in unknown})
        tree_cache.update(disease_tree_lookup(unknown))

    def conditions_in(pmids, human):
        entries = {}
        for pmid in pmids:
            paper = fetched.get(pmid)
            if not paper:
                continue
            for heading in paper["mesh"]:
                if heading["ui"] in SKIP_DISEASE_UIS or not is_disease(tree_cache.get(heading["ui"], [])):
                    continue
                # An induced animal model is not a human disease studied in people.
                if human and "Experimental" in heading["name"]:
                    continue
                if not set(heading["qualifiers"]) & TREATMENT_QUALIFIERS:
                    continue
                entry = entries.setdefault(
                    heading["ui"], {"mesh_ui": heading["ui"], "name": heading["name"], "pmids": []}
                )
                if pmid not in entry["pmids"]:
                    entry["pmids"].append(pmid)
        return summarise(entries)

    def summarise(entries):
        rows = []
        for entry in entries.values():
            if len(entry["pmids"]) < MIN_PAPERS_PER_CONDITION:
                continue
            types = {"meta_analysis": 0, "rct": 0, "clinical_trial": 0, "other": 0}
            for pmid in entry["pmids"]:
                pts = set(fetched[pmid]["publication_types"])
                if pts & {"Meta-Analysis", "Systematic Review"}:
                    types["meta_analysis"] += 1
                elif "Randomized Controlled Trial" in pts:
                    types["rct"] += 1
                elif any(pt.startswith("Clinical Trial") for pt in pts):
                    types["clinical_trial"] += 1
                else:
                    types["other"] += 1

            def rank(pmid):
                # Strongest designs first, then newest.
                pts = set(fetched[pmid]["publication_types"])
                strength = 0 if pts & {"Meta-Analysis", "Systematic Review"} else (
                    1 if "Randomized Controlled Trial" in pts else 2)
                return (strength, -(fetched[pmid]["year"] or 0))

            rows.append({
                "mesh_ui": entry["mesh_ui"],
                "name": entry["name"],
                "paper_count": len(entry["pmids"]),
                "by_design": types,
                "pmids": sorted(entry["pmids"], key=rank)[:MAX_PAPERS_PER_CONDITION],
            })
        rows.sort(key=lambda r: (-r["paper_count"], r["name"]))
        return rows[:MAX_CONDITIONS]

    condition_rows = conditions_in(clinical_ids, human=True)
    preclinical_rows = conditions_in(preclinical_ids, human=False)

    keep = set(shown)
    for row in condition_rows + preclinical_rows:
        keep.update(row["pmids"])
    for pmid in keep:
        if pmid in fetched:
            papers[pmid] = strip_for_storage(fetched[pmid])

    def present(ids):
        return [i for i in ids if i in fetched]

    return {
        "id": medicine["id"],
        "name": medicine["name"],
        "kind": medicine["kind"],
        "pubmed_query": focus,
        "pubmed_url": "https://pubmed.ncbi.nlm.nih.gov/?term=" + urllib.parse.quote(focus),
        "pubmed_url_all": "https://pubmed.ncbi.nlm.nih.gov/?term=" + urllib.parse.quote(query),
        "counts": {
            "all": total,
            "focused": focus_total,
            "systematic_reviews_and_meta_analyses": meta_count,
            "clinical_trials": trial_count,
            "human_clinical_pool": clinical_count,
            "clinical_pool_examined": len(clinical_ids),
            "preclinical_pool": preclinical_count,
            "preclinical_pool_examined": len(preclinical_ids),
        },
        "meta_analyses": present(meta_ids),
        "clinical_trials": present(trial_ids),
        "recent": present(recent_ids),
        "conditions_studied": condition_rows,
        "conditions_preclinical": preclinical_rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="*", help="medicine ids to refresh, keeping the rest")
    args = parser.parse_args()

    existing = {"medicines": {}, "papers": {}}
    if args.only and OUTPUT.exists():
        existing = json.loads(OUTPUT.read_text(encoding="utf-8"))

    medicines = load_medicines()
    if args.only:
        medicines = [m for m in medicines if m["id"] in set(args.only)]
    papers = dict(existing.get("papers", {}))
    records = dict(existing.get("medicines", {}))
    tree_cache = {}
    for medicine in medicines:
        records[medicine["id"]] = harvest(medicine, papers, tree_cache)

    # Keep only papers some medicine still points at.
    referenced = set()
    for record in records.values():
        referenced.update(record["meta_analyses"] + record["clinical_trials"] + record["recent"])
        for row in record["conditions_studied"] + record.get("conditions_preclinical", []):
            referenced.update(row["pmids"])
    papers = {pmid: papers[pmid] for pmid in sorted(referenced, key=int) if pmid in papers}

    document = {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": (
            "PubMed via NCBI E-utilities (esearch, efetch) and the MeSH RDF/SPARQL "
            "service of the U.S. National Library of Medicine. Titles, authors, journals, "
            "identifiers and conclusions are copied verbatim from PubMed records."
        ),
        "method": {
            "conditions_studied": (
                "MeSH disease headings (tree C or F03) that NLM indexers attached to human "
                "clinical papers about the medicine (named in the title, or a major MeSH topic for a drug) with a treatment qualifier ("
                + ", ".join(sorted(TREATMENT_QUALIFIERS)) + ")."
            ),
            "conditions_preclinical": (
                "The same MeSH rule applied to animal studies about the herb (animals[mh] NOT "
                "humans[mh]). These show what has been tested in the lab, not in people."
            ),
            "preclinical_filter": FILTER_PRECLINICAL,
            "clinical_filter": FILTER_CLINICAL,
            "clinical_pool_size": N_CLINICAL_POOL,
        },
        "medicines": records,
        "papers": papers,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Wrote {OUTPUT} ({len(records)} medicines, {len(papers)} papers)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
