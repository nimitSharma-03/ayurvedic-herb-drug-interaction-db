"""PubMed access through NCBI E-utilities, standard library only.

Used two ways:

  * scripts/fetch_literature.py harvests the per-medicine paper lists offline.
  * hdi/ai_qa.py searches PubMed live for a question, so an answer can rest on
    papers beyond the stored ones.

Every field returned is copied from the PubMed record (title, authors,
journal, year, volume, issue, pages, DOI, PMC id, publication types, abstract).
Nothing is generated here.
"""

import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
TOOL = "hdi-lookup"
USER_AGENT = "hdi-lookup/1.0 (research literature lookup)"
ABSTRACT_LIMIT = 2200

_last_call = [0.0]


class PubMedUnavailable(RuntimeError):
    pass


def _pause():
    gap = 0.12 if os.environ.get("NCBI_API_KEY") else 0.36
    wait = _last_call[0] + gap - time.time()
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.time()


def request(path, params, post=False, timeout=30, attempts=3):
    params = dict(params)
    params["tool"] = TOOL
    if os.environ.get("NCBI_API_KEY"):
        params["api_key"] = os.environ["NCBI_API_KEY"]
    encoded = urllib.parse.urlencode(params)
    url = path if path.startswith("http") else f"{EUTILS}/{path}"
    last = None
    for attempt in range(attempts):
        _pause()
        try:
            if post:
                req = urllib.request.Request(url, data=encoded.encode(), headers={"User-Agent": USER_AGENT})
            else:
                req = urllib.request.Request(f"{url}?{encoded}", headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001 -- retried, then reported
            last = exc
            time.sleep(1.0 * (attempt + 1))
    raise PubMedUnavailable(f"PubMed did not answer: {last}")


def esearch(term, retmax=10, sort="relevance", timeout=30):
    raw = request(
        "esearch.fcgi",
        {"db": "pubmed", "term": term, "retmax": retmax, "sort": sort, "retmode": "json"},
        timeout=timeout,
    )
    result = json.loads(raw).get("esearchresult", {})
    return int(result.get("count", 0) or 0), list(result.get("idlist", []))


def efetch(pmids, timeout=40):
    if not pmids:
        return []
    raw = request(
        "efetch.fcgi", {"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"},
        post=True, timeout=timeout,
    )
    root = ET.fromstring(raw)
    return [parse_article(node) for node in root.findall("PubmedArticle")]


def _text(node):
    if node is None:
        return ""
    return re.sub(r"\s+", " ", "".join(node.itertext())).strip()


def _year(node):
    for path in (
        "MedlineCitation/Article/Journal/JournalIssue/PubDate/Year",
        "MedlineCitation/Article/ArticleDate/Year",
    ):
        value = node.findtext(path)
        if value:
            return int(value)
    medline = node.findtext("MedlineCitation/Article/Journal/JournalIssue/PubDate/MedlineDate")
    if medline:
        match = re.search(r"(19|20)\d\d", medline)
        if match:
            return int(match.group(0))
    return None


def _conclusion(abstract_node):
    """The abstract's own conclusion, verbatim, or else its last two sentences."""
    if abstract_node is None:
        return None, None
    parts = abstract_node.findall("AbstractText")
    for part in parts:
        label = (part.get("Label") or part.get("NlmCategory") or "").lower()
        if "conclusion" in label or label in {"interpretation", "implications"}:
            text = _text(part)
            if text:
                return text, "conclusion"
    full = " ".join(_text(p) for p in parts).strip()
    if not full:
        return None, None
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", full)
    return " ".join(sentences[-2:]).strip(), "last_sentences"


def parse_article(node):
    citation = node.find("MedlineCitation")
    article = citation.find("Article")
    pmid = citation.findtext("PMID")
    authors = []
    for author in article.findall("AuthorList/Author"):
        last = author.findtext("LastName")
        initials = author.findtext("Initials")
        collective = author.findtext("CollectiveName")
        if last:
            authors.append(f"{last} {initials}".strip() if initials else last)
        elif collective:
            authors.append(collective)
    ids = {}
    for aid in node.findall("PubmedData/ArticleIdList/ArticleId"):
        ids[aid.get("IdType")] = (aid.text or "").strip()
    abstract = article.find("Abstract")
    conclusion, conclusion_kind = _conclusion(abstract)
    abstract_text = " ".join(
        ((p.get("Label") + ": ") if p.get("Label") else "") + _text(p)
        for p in (abstract.findall("AbstractText") if abstract is not None else [])
    ).strip()
    mesh = []
    for heading in citation.findall("MeshHeadingList/MeshHeading"):
        desc = heading.find("DescriptorName")
        if desc is None:
            continue
        mesh.append({
            "ui": desc.get("UI"),
            "name": _text(desc),
            "major": desc.get("MajorTopicYN") == "Y",
            "qualifiers": [_text(q).lower() for q in heading.findall("QualifierName")],
        })
    issue = article.find("Journal/JournalIssue")
    return {
        "pmid": pmid,
        "title": _text(article.find("ArticleTitle")).rstrip(),
        "authors": authors,
        "journal": _text(article.find("Journal/Title")),
        "journal_abbrev": _text(article.find("Journal/ISOAbbreviation")) or None,
        "year": _year(node),
        "volume": issue.findtext("Volume") if issue is not None else None,
        "issue": issue.findtext("Issue") if issue is not None else None,
        "pages": article.findtext("Pagination/MedlinePgn"),
        "doi": ids.get("doi") or None,
        "pmcid": ids.get("pmc") or None,
        "publication_types": [_text(pt) for pt in article.findall("PublicationTypeList/PublicationType")],
        "conclusion": conclusion,
        "conclusion_kind": conclusion_kind,
        "abstract": abstract_text or None,
        "mesh": mesh,
    }


def for_storage(paper):
    """A paper without its MeSH list and with the abstract trimmed."""
    stored = {k: v for k, v in paper.items() if k != "mesh"}
    if stored.get("abstract") and len(stored["abstract"]) > ABSTRACT_LIMIT:
        stored["abstract"] = stored["abstract"][:ABSTRACT_LIMIT].rsplit(" ", 1)[0] + " …"
    return stored


def pubmed_url(pmid):
    return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
