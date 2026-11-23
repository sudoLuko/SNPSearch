from database import DB_PATH
import sys
import time
from bs4 import BeautifulSoup
import requests
from urllib.parse import urljoin, urldefrag
import argparse
import datetime
from datetime import timezone
from email.utils import parsedate_to_datetime
from database import (
    connect, initalize_hpa,
    fetch_next_url, get_page,
    save_page, add_to_queue,
    remove_from_queue, display_crawl_stats,
    increment_attempts, add_to_failed,
    requeue, get_current_item,
    add_hpa_gene
)
from crawl_helpers import load_robots
from crawler import ATTEMPT_LIMIT, crawler_identity

HPA_DB_PATH = DB_PATH.with_name("hpa.db")
HPA_PREFIX = "https://www.proteinatlas.org"

# seed the hpa queue with ensembl_ids from the Wikipedia crawl
def seed_hpa_queue(conn, ensembl_ids):
    for gene_id in sorted(ensembl_ids):
        if add_hpa_gene(conn, gene_id):
            url = f"{HPA_PREFIX}/{gene_id}"
            add_to_queue(conn, url, depth=0)


def crawl_hpa(conn, crawl_limit):
    print("╔════════════════════╗")
    print("║  Crawl beginning   ║")
    print("╚════════════════════╝")

    stats = display_crawl_stats(conn)

    print(f"[+] Loaded {stats['crawl']} previously crawled pages")

    # the HPA queue is seeded before starting crawling
    if stats["queue"] > 0:
        print(f"[+] Reconstructed {stats['queue']} unfollowed URLs")
    else:
        print("[i] No pending HPA URLs.")
        return

    print()

    # load robots.txt rules for HPA
    parser, delay = load_robots(HPA_PREFIX, crawler_identity)

    # crawl until the page limit is reached or the queue is empty
    i = 0
    while i < crawl_limit:
        next = fetch_next_url(conn)
        if next is None: return

        url = next["url"]
        page = get_page(conn, url)

        # skip urls that have already been saved
        if page is not None and page["fetched_at"] is not None:
            remove_from_queue(conn, url)
            conn.commit()
            continue

        # give up on urls that have failed too many times
        if next["attempts"] >= ATTEMPT_LIMIT:
            add_to_failed(conn, url, next["attempts"], "Attempt limit reached.")
            remove_from_queue(conn, url)
            conn.commit()
            continue

        print("[i] Respecting robots.txt  [o_o]", flush=True)

        # only fetch urls that robots.txt allows
        if parser.can_fetch(crawler_identity, url):
            print(f"→ Crawling   {url}", flush=True)
            time.sleep(delay)

            increment_attempts(conn, url)
            conn.commit()
            try:
                response = requests.get(
                    url=url,
                    headers={"User-Agent": crawler_identity},
                    timeout=10,
                    allow_redirects=False
                )
            except Exception as e:
                # if there is a network error then send the url to the back of the queue to retry later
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

        # HPA will serve 301s when a URL is requested with only an Ensembl ID
        # if 301 then check where hpa is redirecting the gene lookup
        if response.status_code == 301:
            redirect = response.headers.get("location")
            # if the location header is missing then move the original url to failed_urls
            if redirect is None: 
                add_to_failed(conn, url, next["attempts"], "Page not found.")
                remove_from_queue(conn, url)

                conn.commit()
                continue

            # if redirect does not start with HPA_PREFIX then we have moved outside of HPA
            redirect_url = urljoin(response.url, redirect)
            if not redirect_url.startswith(HPA_PREFIX + "/"):
                add_to_failed(conn, url, next["attempts"], "Page redirected to site outside of HPA.")
                remove_from_queue(conn, url)

                conn.commit()
                continue

            # if we can fetch the redirected page then request it
            if parser.can_fetch(crawler_identity, redirect_url):
                print(f"→ Crawling   {redirect_url}", flush=True)
                time.sleep(delay)

                increment_attempts(conn, url)
                conn.commit()
                try:
                    response = requests.get(
                        url=redirect_url,
                        headers={"User-Agent": crawler_identity},
                        timeout=10,
                        allow_redirects=False
                    )
                except Exception as e:
                    # if there is a network error then send the url to the back of the queue to retry later
                    print(f"[ERROR] Could not fetch page with error code: {e}")

                    requeue(conn, url)
                    conn.commit()
                    continue
            else:
                add_to_failed(conn, url, next["attempts"], "Blocked by robots.txt.")
                remove_from_queue(conn, url)
                conn.commit()
    
                print(f"  ✗ Blocked by robots   {redirect_url}")
                print()
                continue


        # handle common response failure codes
        if not response.ok:
            # 429 too many requests: wait for Retry-After (or 60s) then try again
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

            # 500-599 server error: send to the back of the queue
            if response.status_code in range(500, 600):
                print(f"  ✗ {response.status_code} {response.reason}")
                print()

                requeue(conn, url)
                conn.commit()
                continue
            # 400-400 client error: move to failed_urls
            elif response.status_code in range(400, 500) and response.status_code != 429:
                print(f"  ✗ {response.status_code} {response.reason}")
                print()

                add_to_failed(conn, url, get_current_item(conn, url)["attempts"], response.status_code)
                remove_from_queue(conn, url)
                conn.commit()
                continue

            continue

        # only save pages with status 200
        if response.status_code != 200:
            add_to_failed(conn, url, get_current_item(conn, url)["attempts"], response.status_code)
            remove_from_queue(conn, url)
            conn.commit()
            continue

        # only keep html pages
        content = response.headers.get("Content-Type", "").lower()

        if "text/html" not in content:
            remove_from_queue(conn, url)
            conn.commit()

            print(f"  ✗ Skipped non-HTML content")
            print()
            continue

        soup = BeautifulSoup(response.text, "html.parser")

        # HPA's gene pages use the final URL after redirects.
        canonical_url = urldefrag(response.url).url

       # if canonical page is already saved then current url is a duplicate
        if canonical_url != url:
            page = get_page(conn, canonical_url)
            if page is not None and page["fetched_at"] is not None:
                add_to_failed(conn, url, get_current_item(conn, url)["attempts"], f"duplicate of {canonical_url}")
                remove_from_queue(conn, url)
                conn.commit()

                print(f"  ✗ Duplicate of {canonical_url}")
                print()
                continue

        # save the page title or fall back to the canonical url if no title is found
        title = soup.find("title")
        if title is None:
            title = canonical_url
        else:
            title = title.get_text().strip()

        save_page(conn, canonical_url, title, response.text)

        # when depth=0 add the four section urls to the queue at depth 1
        postfixes = ["/tissue", "/single+cell", "/cancer", "/subcellular"]
        for postfix in postfixes:
            if next["depth"] == 0:
                new_url = canonical_url + postfix
                add_to_queue(conn, new_url, depth=1)

        remove_from_queue(conn, url)
        conn.commit()

        i += 1
        print(f"  ✓ Saved  [{i}/{crawl_limit}]")
        print()


if __name__ == "__main__":
    parse_commands = argparse.ArgumentParser()
    parse_commands.add_argument("-pages", type=int)
    parse_commands.add_argument("-ensembl-ids", nargs="+")

    args = parse_commands.parse_args()

    if not args.pages or args.pages < 0:
        print("[ERROR] Page limit must be passed as argument with '-pages 50'")
        sys.exit(1)

    conn = connect(HPA_DB_PATH)
    try:
        with conn:
            initalize_hpa(conn)
            if args.ensembl_ids:
                seed_hpa_queue(conn, args.ensembl_ids)

        crawl_hpa(conn, args.pages)
    finally:
        conn.close()
