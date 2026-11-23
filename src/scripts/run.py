import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from database import DB_PATH
from hpa_crawler import HPA_DB_PATH

"""
Orchestrate the crawlers with keeping the HPA queue full from the Wikipedia crawl
    + provide one interface to manage both crawls through
"""

seed_url = "https://en.wikipedia.org/wiki/Methylenetetrahydrofolate_reductase"
page_limit = 5000
hpa_batch_size = 1000

# return true if the queue has one row in it or more, return false if HPA_DB does not exist or has no rows
def hpa_queue_has_work():
    if HPA_DB_PATH.exists():
        hpa_db = sqlite3.connect(HPA_DB_PATH.as_uri() + "?mode=ro", uri=True)
        hpa_db.row_factory = sqlite3.Row

        hpa_data = hpa_db.execute("""
            SELECT 1
            FROM queue
            LIMIT 1
        """)

        hpa_saved_db_row = hpa_data.fetchone()
        hpa_db.close()

        if hpa_saved_db_row is not None:
            return True

    return False


if __name__ == "__main__":
    # start the wiki crawl in the background
    wiki = subprocess.Popen([
        sys.executable, "src/crawler.py",
        "-url", seed_url,
        "-pages", str(page_limit)
    ])

    # wait for DB_PATH to exist or for the wiki crawler to exit
    while not DB_PATH.exists():
        status = wiki.poll()
        if status is not None: break
        if status is None: time.sleep(5)

    if not DB_PATH.exists():
        sys.exit(f"Wiki crawl exited with code {status} and the database was never created.")

    # status could have returned an error so ensure that DB_PATH exists before connecting
    if DB_PATH.exists():
        # open a connection to the database and query for one row
        #   if database is populated seed hpa_genes with hpa_seed.py
        while True:
            status = wiki.poll()

            wiki_db = sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)
            wiki_db.row_factory = sqlite3.Row

            try:
                data = wiki_db.execute("""
                    SELECT 1
                    FROM crawl
                    WHERE fetched_at IS NOT NULL
                    LIMIT 1
                """)
            except sqlite3.OperationalError as e:
                sys.exit(f"SQLite3 error code: {e}")


            saved_db_row = data.fetchone()
            wiki_db.close()

            # if crawl is populated then run hpa_seed.py
            if saved_db_row is not None:
                subprocess.run([sys.executable, "src/scripts/hpa_seed.py"], check=True)

                if hpa_queue_has_work(): break      # exit loop when hpa queue has work in it

            # sleep if queue has not been populated
            #   if status indicates that wiki crawl is done or errored, exit
            if status is not None:
                if status == 0: sys.exit(0)
                else: sys.exit(f"Wiki exited with code {status}")
            else:
                time.sleep(5)              
 

    # when hpa_queue has work then run hpa_crawler over queue
    while True:
        while hpa_queue_has_work():
            hpa = subprocess.run([
                sys.executable, "src/hpa_crawler.py",
                "-pages", str(hpa_batch_size),
            ], check=True)

        if status is not None:
            if status == 0: sys.exit(0)
            else: sys.exit(f"Wiki exited with code {status}")
        else:
            time.sleep(5)

            status = wiki.poll()
            subprocess.run([sys.executable, "src/scripts/hpa_seed.py"], check=True)



        
