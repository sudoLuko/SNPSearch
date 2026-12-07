# Adapted from Emma Eccle's CS454 HW Whoosh implementation

from math import log1p, ceil

from whoosh import index
from whoosh.fields import Schema, ID, TEXT, KEYWORD
from whoosh.qparser import MultifieldParser, AndGroup, OrGroup
from whoosh.analysis import IDAnalyzer
from whoosh.scoring import BM25F
from whoosh.query import And, Or, Term, Every

from database import PROCESSED_DB_PATH, connect, load_pagerank, get_documents

import json


INDEX_PATH = PROCESSED_DB_PATH.parent / "index"
FIELD_BOOSTS = {
    "title": 2.0,
    "text": 1.0,
    "summary": 1.0,
    "gene_symbol": 10.0,
    "ensembl_id": 10.0,
    "aliases": 3.0,
    "rsids": 10.0,
}


schema = Schema(
    id=ID(stored=True, unique=True),
    url=ID(stored=True),
    title=TEXT(stored=True),
    text=TEXT(),
    summary=TEXT(stored=True),

    source=ID(stored=True),
    page_types=KEYWORD(stored=True, lowercase=True),
    section=ID(stored=True),

    gene_symbol=ID(stored=True, analyzer=IDAnalyzer(lowercase=True)),
    ensembl_id=ID(stored=True, analyzer=IDAnalyzer(lowercase=True)),
    aliases=KEYWORD(lowercase=True, commas=True),
    rsids=KEYWORD(stored=True, lowercase=True)
)


def parse_input():
    query = input("Enter search query (or 'quit'): ").strip()

    if query.lower() == "quit":
        return None
    
    mode = input("Search mode (AND/OR) [OR]: ").strip().upper()

    if mode not in ("AND", "OR"):
        mode = "OR"

    limit = input("Number of results [10]: ").strip()
    if limit.isnumeric():
        limit = int(limit)
    else:
        limit = 10
    return query, mode, limit


# makes index and adds processed pages
def build_index(pages):
    INDEX_PATH.mkdir(parents=True, exist_ok=True)

    idx = index.create_in(str(INDEX_PATH), schema)

    writer = idx.writer()

    for i, page in enumerate(pages, 1):
        writer.add_document(
            id=page["id"],
            url=page["url"],
            title=page["title"],
            text=page["text"],
            summary=page["summary"],
            source=page["source"],
            page_types=" ".join(page["page_types"]),
            section=page["section"],
            gene_symbol=page["gene_symbol"],
            ensembl_id=page["ensembl_id"],
            aliases=",".join(page["aliases"]),
            rsids=" ".join(page["rsids"])
        )

        if i % 500 == 0:
            print(f"Indexed {i} pages...")

    print("Committing index")
    writer.commit()

    return idx


class PageRankWeighting(BM25F):
    use_final = True

    def __init__(self, pagerank):
        super().__init__()
        self.pagerank = pagerank

    def final(self, searcher, docnum, score):
        doc_id = searcher.stored_fields(docnum)["id"]
        rank = self.pagerank.get(doc_id, 1.0)

        return score + log1p(rank)


def apply_filters(query, filters):
    """Apply field filters to a query.

    Args:
        query: Whoosh query object or None
        filters: dict of field-value pairs to filter with

    Returns:
        Combined query with filters (AND)
    """
    conditions = [query] if query is not None else []

    for field, value in filters.items():
        if value and value.strip():
            conditions.append(Term(field, value.strip().lower()))

    return And(conditions) if conditions else Every()

def search(idx, query, mode="OR", page=1, filters=None):
    """Search the index using BM25F and PageRank

    Args:
        idx: Whoosh search index
        query: Keyword query. Can be empty for filter-only searches
        mode: Combine keywords using "AND" or "OR" (default)
        page: Results page, starting at 1 (10 results per page)
        filters: Optional dictionary of exact field matches. Supported
            fields are source, page_types, section, gene_symbol,
            ensembl_id, and rsids. Filters are combined using AND. May add
            additional fields in the future for advanced search.

    """
    conn = connect(PROCESSED_DB_PATH)
    pagerank = load_pagerank(conn)
    conn.close()

    with idx.searcher(weighting=PageRankWeighting(pagerank)) as searcher:
        group = AndGroup if mode.upper() == "AND" else OrGroup

        parser = MultifieldParser(
            list(FIELD_BOOSTS),
            schema=idx.schema,
            group=group,
            fieldboosts=FIELD_BOOSTS,
        )

        parsed_query = parser.parse(query) if query.strip() else None
        parsed_query = apply_filters(parsed_query, filters or {})

        results = searcher.search_page(parsed_query, page, pagelen=10)

        # results.pagecount understates the amount of pages because it only counts the matches it looked at
        # instead, find the resultant docs returned for a query and divide by the number of results on a page
        matched_docs = len(list(searcher.docs_for_query(parsed_query)))
        pagecount = ceil(matched_docs / 10)

        return {
            "results": [dict(result) for result in results],
            "total": matched_docs,
            "page": results.pagenum,
            "pages": pagecount
        }


def lookup_panel(idx, query):
    query = query.strip().lower()

    if not query:
        return None

    identifier_query = Or([
        Term("gene_symbol", query),
        Term("ensembl_id", query),
        Term("rsids", query)
    ])

    with idx.searcher() as searcher:
        matches = searcher.search(identifier_query, limit=None)
        docs = [dict(match) for match in matches]

    if not docs:
        return None

    # Pick summary page if available, otherwise first match
    doc = docs[0]

    for source, section in [("wikipedia", ""), ("hpa", "summary")]:
        for candidate in docs:
            if candidate["source"] == source and candidate["section"] == section:
                doc = candidate
                break
        else:
            continue
        break

    # Retrieve metadata and related gene documents
    conn = connect(PROCESSED_DB_PATH)

    metadata = json.loads(conn.execute(
        "SELECT metadata FROM documents WHERE id = ?",
        (doc["id"],)
    ).fetchone()["metadata"])

    related = []

    if doc["ensembl_id"]:
        related = list(get_documents(conn, ensembl_id=doc["ensembl_id"]))

    conn.close()

    facts = [
        ("Gene symbol", doc["gene_symbol"]),
        ("Ensembl ID", doc["ensembl_id"])
    ]

    # SNP panel
    if query in doc["rsids"].split():
        title = query
        variant = metadata.get("variants", {}).get(query, {})

        for label, value in variant.items():
            if label in ["Gene", "Ensembl"]:
                continue

            if str(value).lower() in [query, query.removeprefix("rs")]:
                continue

            if value == "Meta-analysis Overview":
                continue
            
            facts.append((label, value))

    # Gene panel
    else:
        title = doc["gene_symbol"] or doc["ensembl_id"]

        for page in related:
            if page["source"] == "hpa" and page["section"] == "summary":
                for label in ["Tissue specificity", "Main location"]:
                    facts.append((label, page["metadata"].get(label)))
                break

    # Collect sources
    source_names = {
        "wikipedia": "Wikipedia",
        "hpa": "Human Protein Atlas"
    }

    sources = [(source_names[doc["source"]], doc["url"])]

    for page in related:
        if page["source"] == "wikipedia" or page["section"] == "summary":
            sources.append((source_names[page["source"]], page["url"]))

    return {
        "title": title,
        "summary": doc["summary"],
        "facts": [(label, value) for label, value in facts if value],
        "sources": list(dict.fromkeys(sources))
    }