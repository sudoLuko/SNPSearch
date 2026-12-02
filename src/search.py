# Adapted from Emma Eccle's CS454 HW Whoosh implementation

from math import log1p

from whoosh import index
from whoosh.fields import Schema, ID, TEXT, KEYWORD
from whoosh.qparser import MultifieldParser, AndGroup, OrGroup
from whoosh.analysis import IDAnalyzer
from whoosh.scoring import BM25F

from database import PROCESSED_DB_PATH, connect, load_pagerank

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


# do the main thing
def search(idx, query, mode="OR", page=1):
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

        parsed_query = parser.parse(query)
        results = searcher.search_page(parsed_query, page, pagelen=10)

        return {
            "results": [dict(result) for result in results],
            "total": len(results.results),
            "page": results.pagenum,
            "pages": results.pagecount
        }