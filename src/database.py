import sqlite3
import zlib
from datetime import datetime, timezone
from pathlib import Path
import json

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "database.db"
PROCESSED_DB_PATH = DB_PATH.with_name("processed.db")


def connect(db_path=DB_PATH):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")            
    conn.row_factory = sqlite3.Row                  # access row values by column name
    return conn

def initialize(conn): 
    cursor = conn.cursor()

    # raw crawl data: stores pages that we have crawled
    # store compressed html to keep the database small
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS crawl (
        id INTEGER PRIMARY KEY,
        url TEXT NOT NULL UNIQUE,
        title TEXT,
        html BLOB,
        fetched_at TEXT
        )
    """)

    # crawl queue: stores the queue for crawling
    # crawl lower depths first, starting with seeds at depth 0
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS queue (
        id INTEGER PRIMARY KEY,
        url TEXT NOT NULL UNIQUE,
        depth INTEGER NOT NULL DEFAULT 0,
        attempts INTEGER NOT NULL DEFAULT 0
        )
    """)

    # links table: represents the relationships between the pages we have crawled
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS links (
        source_page_id INTEGER NOT NULL REFERENCES crawl(id),
        destination_page_id INTEGER NOT NULL REFERENCES crawl(id),
        PRIMARY KEY (source_page_id, destination_page_id)
        )
    """)

    # failed urls table stores urls the crawler did not keep
    # reason stores an http status code or a short explanation
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS failed_urls (
        id INTEGER PRIMARY KEY,
        url TEXT NOT NULL UNIQUE,
        attempts INTEGER NOT NULL,
        reason TEXT,
        failed_at TEXT
        )
    """)

    # index the queue so sqlite can fetch urls in depth and id order
    cursor.execute("CREATE INDEX IF NOT EXISTS queue_order ON queue(depth, id)")

# HPA crawl
# create the crawl and the hpa_genes tables
# both crawls get there own database files with the same base tables
def initalize_hpa(conn):
    initialize(conn)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS hpa_genes (
            ensembl_id TEXT NOT NULL PRIMARY KEY,
            summary_text TEXT 
        )
    """)

# add the ensembl id if it is new
def add_hpa_gene(conn, gene_id):
    cursor = conn.execute("INSERT INTO hpa_genes (ensembl_id) VALUES (?) ON CONFLICT(ensembl_id) DO NOTHING", (gene_id,))
    return cursor.rowcount == 1

# functions for queue 
def fetch_next_url(conn):
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, url, depth, attempts
        FROM queue
        ORDER BY depth, id
        LIMIT 1
    """)

    next = cursor.fetchone()
    if next is not None:
        return next
    else:
        return None

def add_to_queue(conn, url, depth=0):
    cursor = conn.cursor()

    # skip urls already in failed_urls
    cursor.execute(
        "SELECT id FROM failed_urls WHERE url = ?",
        (url,)
    )
    if cursor.fetchone() is not None: return False

    # skip urls that have already been fetched
    cursor.execute(
        "SELECT id FROM crawl WHERE url = ? AND fetched_at NOT NULL",
        (url,)
    )
    if cursor.fetchone() is not None: return False

    cursor.execute(
        "INSERT INTO queue (url, depth) VALUES (?, ?) ON CONFLICT(url) DO NOTHING",
        (url, depth)
    )
    return cursor.rowcount == 1


def remove_from_queue(conn, url):
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM queue WHERE url = ?",
        (url, )
    )
    return cursor.rowcount == 1

# move the url to the back of its depth level and keep its attempt count
def requeue(conn, url):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT depth, attempts FROM queue WHERE url = ?",
        (url,)
    )
    row = cursor.fetchone()
    if row is None: return False

    depth = row["depth"]
    attempts = row["attempts"]

    remove_from_queue(conn, url)
    cursor.execute(
        "INSERT INTO queue (url, depth, attempts) VALUES (?, ?, ?) ON CONFLICT(url) DO NOTHING",
        (url, depth, attempts)
    )

    return cursor.rowcount == 1


def get_current_item(conn, url):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT url, depth, attempts FROM queue WHERE url = ?",
        (url, )
    )
    item = cursor.fetchone()
    if item is not None:
        return item
    else:
        return None

def increment_attempts(conn, url):
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE queue SET attempts = attempts + 1 WHERE url = ?",
        (url,)
    )
    return cursor.rowcount == 1

# functions for crawl 
def get_page(conn, url):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM crawl WHERE url = ?",
        (url,)
    )

    page = cursor.fetchone()
    if page is not None:
        return page
    else:
        return None

def save_page(conn, url, title, html):
    fetched_at = datetime.now(timezone.utc).isoformat()
    compressed_html = zlib.compress(html.encode("utf-8"))         # compress the html before saving it
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO crawl (url, title, html, fetched_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(url) DO UPDATE SET
            title = excluded.title,
            html = excluded.html,
            fetched_at = excluded.fetched_at
        """,(url, title, compressed_html, fetched_at)
    )
    return cursor.rowcount == 1

def get_html(page):
    if page is None or page["html"] is None: return None
    return zlib.decompress(page["html"]).decode("utf-8")         # decompress the html and decode it to a string

def get_id(conn, url):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id FROM crawl WHERE url = ?",
        (url,)
    )
    row = cursor.fetchone()
    if row is not None:
        return row[0]
    else:
        # create a placeholder so links can point to this url before it is fetched
        cursor.execute(
            "INSERT INTO crawl (url) VALUES (?)",
            (url,)
        )
        return cursor.lastrowid

# functions for links 
def save_page_link(conn, source_page_id, destination_page_id):
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO links (source_page_id, destination_page_id)
        VALUES (?, ?)
        ON CONFLICT(source_page_id, destination_page_id) DO NOTHING
    """, (source_page_id, destination_page_id)
    )
    return cursor.rowcount == 1

# general crawl stats display 
def display_crawl_stats(conn):
    stats = {}
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM queue")
    queue_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM links")
    link_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM crawl WHERE fetched_at NOT NULL")
    crawl_count = cursor.fetchone()[0]

    stats["queue"] = queue_count
    stats["links"] = link_count
    stats["crawl"] = crawl_count

    return stats

# functions for failed_urls
def add_to_failed(conn, url, attempts, reason):
    failed_at = datetime.now(timezone.utc).isoformat()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO failed_urls (url, attempts, reason, failed_at)
        VALUES (?, ?, ?, ?) 
        ON CONFLICT(url) DO NOTHING
        """, (url, attempts, reason, failed_at)
    )
    return cursor.rowcount == 1




# -----------Stuff for the the processed document db-----

def initialize_processed(conn):
    """Initialize the processed document database."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            page_id INTEGER NOT NULL,
            url TEXT NOT NULL,
            title TEXT,
            summary TEXT,
            text TEXT,
            page_types TEXT,
            section TEXT,
            gene_symbol TEXT,
            ensembl_id TEXT,
            aliases TEXT,
            rsids TEXT,
            metadata TEXT
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_ensembl
        ON documents(ensembl_id)
    """)
    conn.commit()


def save_processed_document(conn, doc: dict):
    """Save/update a processed document in the db"""
    
    doc = doc.copy()

    # sqlite doesn't have native array or json types
    for key in ["page_types", "aliases", "rsids", "metadata"]:
        doc[key] = json.dumps(doc[key])

    conn.execute("""
        INSERT OR REPLACE INTO documents (
            id,
            source,
            page_id,
            url,
            title,
            summary,
            text,
            page_types,
            section,
            gene_symbol,
            ensembl_id,
            aliases,
            rsids,
            metadata
        )
        VALUES (
            :id,
            :source,
            :page_id,
            :url,
            :title,
            :summary,
            :text,
            :page_types,
            :section,
            :gene_symbol,
            :ensembl_id,
            :aliases,
            :rsids,
            :metadata
        )
    """, doc)



def get_documents(conn, limit: int = -1, ensembl_id: str | None = None):
    """Retrieve processed documents from the database.
    Args:
        limit: Maximum documents to retrieve (apparently -1 means no limit)
        ensembl_id: If provided, only retrieve documents with this Ensembl ID
    """
    if ensembl_id:
        rows = conn.execute(
            "SELECT * FROM documents WHERE ensembl_id = ? LIMIT ?", (ensembl_id, limit)
        )
    else:
        rows = conn.execute(
            "SELECT * FROM documents LIMIT ?", (limit,)
        )

    for row in rows:
        doc = dict(row)

        doc["page_types"] = json.loads(doc["page_types"])
        doc["aliases"] = json.loads(doc["aliases"])
        doc["rsids"] = json.loads(doc["rsids"])
        doc["metadata"] = json.loads(doc["metadata"])

        yield doc


def get_pages(conn, limit: int = -1):
    """Retrieve fetched pages"""
    rows = conn.execute("""
        SELECT * FROM crawl
        WHERE html IS NOT NULL
        AND fetched_at IS NOT NULL
        ORDER BY id
        LIMIT ?
    """, (limit,))

    yield from rows


def get_graph(conn):
    """Retrieve the adjacency graph of pages and links"""
    pages = conn.execute("""
        SELECT id, url FROM crawl
        WHERE fetched_at IS NOT NULL AND html IS NOT NULL
    """).fetchall()

    links = conn.execute(
        "SELECT source_page_id, destination_page_id FROM links"
    )

    return pages, links


def save_pagerank(conn, scores):
    """Save PageRank scores to the database"""

    conn.execute("""
        CREATE TABLE IF NOT EXISTS pagerank (
            id TEXT PRIMARY KEY,
            score REAL NOT NULL
        )
    """)

    conn.executemany("""
        INSERT INTO pagerank (id, score)
        VALUES (?, ?)
        ON CONFLICT(id) DO UPDATE SET score = excluded.score
    """, scores)

    conn.commit()


def load_pagerank(conn):
    """Load PageRank scores from the database.
    Returns:
        Dict mapping page IDs to their PageRank scores
    """
    return dict(conn.execute("SELECT id, score FROM pagerank"))