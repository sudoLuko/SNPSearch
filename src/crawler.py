import json
import time
from pathlib import Path
from bs4 import BeautifulSoup
import requests
from urllib.parse import urlsplit, urljoin, urldefrag
from urllib.robotparser import RobotFileParser
import argparse
from database import (
    connect, initialize,
    fetch_next_url, get_page,
    save_page, add_to_queue,
    remove_from_queue, get_id,
    save_page_link, display_crawl_stats,
    increment_attempts, add_to_failed
)
from crawl_helpers import (
    load_robots, get_base_url
)

conn = connect()
crawler_identity = "CS454_Final_StudentBot/1.0 (luke.olson1@wsu.edu)"

ATTEMPT_LIMIT = 10

def main(conn, seed, crawl_limit):
    print("╔════════════════════╗")
    print("║  Crawl beginning   ║")
    print("╚════════════════════╝")

    initialize(conn)
    stats = display_crawl_stats(conn)

    print(f"[+] Loaded {stats["crawl"]} previously crawled pages")

    if stats["queue"] > 0:
        print(f"[+] Reconstructed {stats["queue"]} unfollowed URLs")
    else:
        page = get_page(conn, seed)
        if page is None or page["fetched_at"] is None:  
            add_to_queue(conn, seed)
            conn.commit()
            print(f"[+] Starting fresh from seed: {seed}")
        else:
            print(f"[i] No pending URLs and seed has been saved.")            # seed has been downloaded and queue is empty
            return

    print()

    seed_base = get_base_url(seed)
    parser, delay = load_robots(seed_base, crawler_identity)

    i = 0
    while i < crawl_limit:
        next = fetch_next_url(conn)
        if next is None: return

        url = next["url"]
        page = get_page(conn, url)

        if page is not None and page["fetched_at"] is not None:
            remove_from_queue(conn, url)
            conn.commit()
            continue

        page_id = get_id(conn, url)

        if next["attempts"] >= ATTEMPT_LIMIT:
            add_to_failed(conn, url, next["attempts"], "Attempt limit reached.")
            remove_from_queue(conn, url)
            conn.commit()
            continue

        print("[i] Respecting robots.txt  [o_o]", flush=True)
        
        if parser.can_fetch(crawler_identity, url):
            print(f"→ Crawling   {url}", flush=True)
            time.sleep(delay)

            increment_attempts(conn, url)
            conn.commit()
            try:
                response = requests.get(
                    url=url,
                    headers={"User-Agent": crawler_identity},
                    timeout=10
                )
            except Exception as e:
                print(f"[ERROR] Could not fetch page with error code: {e}")
                continue
        else:
            add_to_failed(conn, url, next["attempts"], "Blocked by robots.txt.")
            remove_from_queue(conn, url)
            conn.commit()

            print(f"  ✗ Blocked by robots   {url}")
            print()
            continue


        if not response.ok:
            if response.status_code == 429:
                print(f"  ✗ {response.status_code} {response.reason}")
                print()

                retry_header = response.headers.get("Retry-After", "").strip()

                if retry_header:
                    time.sleep(int(retry_header))
                    continue
                else:
                    time.sleep(60)
                    continue

            print(f"  ✗ {response.status_code} {response.reason}")
            print()
            continue

        # todo:
        #       finish response handling
        #       parse and save crawl data

