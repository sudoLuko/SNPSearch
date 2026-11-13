import json
import sys
import time
from pathlib import Path
from bs4 import BeautifulSoup
import requests
from urllib.parse import urlsplit, urljoin, urldefrag
from urllib.robotparser import RobotFileParser
import argparse
import datetime
from datetime import timezone
from email.utils import parsedate_to_datetime
from database import (
    connect, initialize,
    fetch_next_url, get_page,
    save_page, add_to_queue,
    remove_from_queue, get_id,
    save_page_link, display_crawl_stats,
    increment_attempts, add_to_failed,
    requeue, get_current_item
)
from crawl_helpers import (
    load_robots, get_base_url
)

crawler_identity = "CS454_Final_StudentBot/1.0 (luke.olson1@wsu.edu)"

ATTEMPT_LIMIT = 10

def main(conn, seed, crawl_limit):
    print("╔════════════════════╗")
    print("║  Crawl beginning   ║")
    print("╚════════════════════╝")

    initialize(conn)
    stats = display_crawl_stats(conn)

    print(f"[+] Loaded {stats['crawl']} previously crawled pages")

    if stats["queue"] > 0:
        print(f"[+] Reconstructed {stats['queue']} unfollowed URLs")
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
                
                requeue(conn, url)
                conn.commit()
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
                    try: 
                        # attempt to convert retry_header to an int
                        wait = int(retry_header)       
                    except ValueError:
                        try: 
                            # retry_header is an HTTP date, subtract current UTC time from retry_header date to get how long to wait
                            header_time = parsedate_to_datetime(retry_header)
                            current_time = datetime.datetime.now(timezone.utc)
                            delta = header_time - current_time
                            wait = delta.total_seconds()
                        except (TypeError, ValueError):
                            # dafault wait is 60s
                            wait = 60

                    wait = max(0, min(wait, 900))       # clamp wait between 0 and 900s (15 min)
                    time.sleep(wait)
                    continue
                else:
                    time.sleep(60)
                    continue

            if response.status_code in range(500, 600):
                print(f"  ✗ {response.status_code} {response.reason}")
                print()

                requeue(conn, url)
                conn.commit()
                continue
            elif response.status_code in range(400, 500) and response.status_code != 429:
                print(f"  ✗ {response.status_code} {response.reason}")
                print()
                
                add_to_failed(conn, url, get_current_item(conn, url)["attempts"], response.status_code)
                remove_from_queue(conn, url)
                conn.commit()
                continue

            continue

        content = response.headers.get("Content-Type", "").lower()
        
        if "text/html" not in content:
            remove_from_queue(conn, url)
            conn.commit()

            print(f"  ✗ Skipped non-HTML content")
            print()
            continue

        soup = BeautifulSoup(response.text, "html.parser")

       
        # todo:
        #       finish response handling
        #       parse and save crawl data

if __name__ == "__main__":
    parse_commands = argparse.ArgumentParser()
    parse_commands.add_argument("-url")
    parse_commands.add_argument("-pages", type=int)

    args = parse_commands.parse_args()

    if not args.url:
        print("[ERROR] URL must be passed as argument with '-url https://www.example.com'")
        sys.exit(1)
    elif not args.pages:
        print("[ERROR] Page limit must be passed as argument with '-pages 50'")
        sys.exit(1)

    conn = connect()
    main(conn, args.url, args.pages)

    conn.close()