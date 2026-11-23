import re
import sqlite3
from bs4 import BeautifulSoup
from database import DB_PATH, connect, get_html, initalize_hpa
from hpa_crawler import HPA_DB_PATH, seed_hpa_queue


if __name__ == "__main__":
    # open wiki_db read-only with sqlite3.connect
    wiki_db = sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)
    wiki_db.row_factory = sqlite3.Row

    ensembl_set = set()
    last_id = 0
    while True:
        # read saved pages in batches and close the connection before parsing html to avoid sqlite3.OperationalError during run.py execution
        data = wiki_db.execute("""
            SELECT id, html
            FROM crawl
            WHERE id > ? AND fetched_at IS NOT NULL
            ORDER BY id
            LIMIT 32
        """, (last_id,))
        
        rows = data.fetchall()
        data.close()

        if not rows: break
        last_id = rows[-1]["id"]    # get id of last row in the batch

        for row in rows:
            html = get_html(row)
            soup = BeautifulSoup(html, "html.parser")

            links = soup.select("table.infobox a[href]")                  # select links inside the infobox (ensembl id links)
            for link in links:
                match = re.search(r"\bENSG[0-9]{11}\b", link["href"])     # matches on ensembl ids starting with "ENSG" and followed by 11 digits
                if match:
                    ensembl_set.add(match.group(0))
                else: continue

    wiki_db.close()

    # open hpa_db, create db if not exists already, and seed with the ensembl_set
    hpa_db = connect(HPA_DB_PATH)

    with hpa_db:
        initalize_hpa(hpa_db)
        seed_hpa_queue(hpa_db, ensembl_set)

    hpa_db.close()
