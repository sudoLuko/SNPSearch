import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "database.db"

def connect(db_path=DB_PATH):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")            
    conn.row_factory = sqlite3.Row                  # allow access by column name -> page["fetched_at"]
    return conn

def initialize(conn): 
    cursor = conn.cursor()

    # raw crawl data: stores pages that we have crawled
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS crawl (
        id INTEGER PRIMARY KEY,
        url TEXT NOT NULL UNIQUE,
        title TEXT,
        html TEXT,
        text TEXT,
        fetched_at TEXT
        )
    """)

    # crawl queue: stores the queue for crawling
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS queue (
        id INTEGER PRIMARY KEY,
        url TEXT NOT NULL UNIQUE,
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

    # failed table: stores the urls that were unable to be crawled during program operation
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS failed_urls (
        id INTEGER PRIMARY KEY,
        url TEXT NOT NULL UNIQUE,
        attempts INTEGER NOT NULL,
        reason TEXT,
        failed_at TEXT
        )
    """)

# functions for queue 
def fetch_next_url(conn):
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, url, attempts
        FROM queue
        ORDER BY id
        LIMIT 1
    """)

    next = cursor.fetchone()
    if next is not None:
        return next
    else:
        return None

def add_to_queue(conn, url):
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO queue (url) VALUES (?) ON CONFLICT(url) DO NOTHING",
        (url,)
    )
    return cursor.rowcount == 1


def remove_from_queue(conn, url):
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM queue WHERE url = ?",
        (url, )
    )
    return cursor.rowcount == 1

def requeue(conn, url):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT attempts FROM queue WHERE url = ?",
        (url,)
    )
    row = cursor.fetchone()
    if row is None: return False

    attempts = row["attempts"]

    remove_from_queue(conn, url)
    cursor.execute(
        "INSERT INTO queue (url, attempts) VALUES (?, ?) ON CONFLICT(url) DO NOTHING",
        (url, attempts)
    )

    return cursor.rowcount == 1


def get_current_item(conn, url):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT url, attempts FROM queue WHERE url = ?",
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

def save_page(conn, url, title, html, text):
    fetched_at = datetime.now(timezone.utc).isoformat()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO crawl (url, title, html, text, fetched_at)
        VALUES (?, ?, ?, ?, ?) 
        ON CONFLICT(url) DO UPDATE SET
            title = excluded.title,
            html = excluded.html,
            text = excluded.text,
            fetched_at = excluded.fetched_at
        """,(url, title, html, text, fetched_at)
    )
    return cursor.rowcount == 1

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


# todo:
#       schemas for structured data for SNPSearch
#       schemas to make include:
#           SNP     for the knowledge panel
#           Gene    for the knowledge panel
