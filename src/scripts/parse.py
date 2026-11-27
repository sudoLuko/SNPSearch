# Script to batch parse pages from the crawl database

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from database import DB_PATH, PROCESSED_DB_PATH, connect, get_pages, get_html, initialize_processed, save_processed_document, get_documents

from parser import parse_wikipedia, parse_hpa

def parse_pages(path, parser, processed, limit):
    conn = connect(path)

    saved = 0
    skipped = 0

    for row in get_pages(conn, limit):
        doc = parser(row, get_html(row))
        if not doc:
            skipped += 1
            continue
        save_processed_document(processed, doc)
        saved += 1

        if saved % 500 == 0:
            processed.commit()
            print(f"Checkpoint: {path.name}: {saved} saved, {skipped} skipped")
        
    processed.commit()
    conn.close()

    print(f"Finished parsing: {path.name}: {saved} saved, {skipped} skipped ")

def main():
    args = argparse.ArgumentParser()
    args.add_argument("--limit", type=int, default=100)
    args.add_argument("--all", action="store_true")
    args.add_argument("--source", choices=["wikipedia", "hpa", "both"], default="both")

    options = args.parse_args()

    limit = -1 if options.all else options.limit
    processed = connect(PROCESSED_DB_PATH)
    initialize_processed(processed)

    if options.source in ["wikipedia", "both"]:
        parse_pages(DB_PATH, parse_wikipedia, processed, limit)
    if options.source in ["hpa", "both"]:
        parse_pages(DB_PATH.with_name("hpa.db"), parse_hpa, processed, limit)

    processed.close()

if __name__ == "__main__":
    main()
    