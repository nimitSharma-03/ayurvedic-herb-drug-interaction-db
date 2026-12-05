"""Research papers and studied conditions for each medicine.

Serves data/literature/literature.json, which scripts/fetch_literature.py
harvests from PubMed and MeSH (see that script for exactly how). This module
only reads the file and joins each medicine's PMIDs to the stored paper
records; it adds nothing of its own.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LITERATURE_JSON = ROOT / "data" / "literature" / "literature.json"

NOTE = (
    "Every paper here is a real PubMed record: its title, authors, journal, year and "
    "identifiers are copied from PubMed, and each links to its PubMed page. A condition "
    "is listed when the National Library of Medicine's indexers tagged a human clinical "
    "paper about this medicine as studying it for treating or preventing that condition. "
    "Being studied for a condition is not proof that it works for it: read the papers' "
    "conclusions, and talk to a doctor before using any medicine for a condition."
)

_cache = {}


def _load(path=None):
    path = Path(path or LITERATURE_JSON)
    key = str(path)
    mtime = path.stat().st_mtime if path.exists() else None
    cached = _cache.get(key)
    if cached and cached[0] == mtime:
        return cached[1]
    document = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    _cache[key] = (mtime, document)
    return document


def is_available(path=None):
    return _load(path) is not None


def paper(pmid, path=None):
    document = _load(path)
    if not document:
        return None
    return document["papers"].get(str(pmid))


def citation(record):
    """The paper with its links filled in, ready to show."""
    if record is None:
        return None
    out = dict(record)
    out["pubmed_url"] = f"https://pubmed.ncbi.nlm.nih.gov/{record['pmid']}/"
    out["doi_url"] = f"https://doi.org/{record['doi']}" if record.get("doi") else None
    out["pmc_url"] = (
        f"https://pmc.ncbi.nlm.nih.gov/articles/{record['pmcid']}/" if record.get("pmcid") else None
    )
    return out


def _papers(document, pmids, include_abstract):
    rows = []
    for pmid in pmids:
        record = document["papers"].get(str(pmid))
        if record is None:
            continue
        row = citation(record)
        if not include_abstract:
            row.pop("abstract", None)
        rows.append(row)
    return rows


def research_for_medicine(medicine_id, include_abstract=False, path=None):
    """The research block for one medicine id, or None when none is stored."""
    document = _load(path)
    if not document:
        return None
    entry = document["medicines"].get(medicine_id)
    if entry is None:
        return None
    def conditions(rows):
        return [
            {
                "name": row["name"],
                "mesh_ui": row["mesh_ui"],
                "mesh_url": f"https://meshb.nlm.nih.gov/record/ui?ui={row['mesh_ui']}",
                "paper_count": row["paper_count"],
                "by_design": row["by_design"],
                "papers": _papers(document, row["pmids"], include_abstract),
            }
            for row in rows
        ]
    return {
        "medicine_id": medicine_id,
        "name": entry["name"],
        "generated_at": document["generated_at"],
        "source": document["source"],
        "pubmed_query": entry["pubmed_query"],
        "pubmed_url": entry["pubmed_url"],
        "pubmed_url_all": entry.get("pubmed_url_all"),
        "counts": entry["counts"],
        "meta_analyses": _papers(document, entry["meta_analyses"], include_abstract),
        "clinical_trials": _papers(document, entry["clinical_trials"], include_abstract),
        "recent": _papers(document, entry["recent"], include_abstract),
        "conditions_studied": conditions(entry["conditions_studied"]),
        "conditions_preclinical": conditions(entry.get("conditions_preclinical", [])),
        "method": document["method"]["conditions_studied"],
        "method_preclinical": document["method"].get("conditions_preclinical"),
        "note": NOTE,
    }
