import sys
import time
from bs4 import BeautifulSoup
import requests
from urllib.parse import urljoin, urldefrag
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
    load_robots, get_base_url,
    is_on_topic
)

crawler_identity = "CS454_Final_StudentBot/1.0 (luke.olson1@wsu.edu)"

ATTEMPT_LIMIT = 10      # crawl attempt limit
MAX_DEPTH = 3           # max depth allowed for wikipedia articles
WIKI_PREFIX = "https://en.wikipedia.org/wiki/"

# words for topic filter found by trial and error through test runs
TOPIC_WORDS = [ r"\b(?:genes?|oncogenes?|pseudogenes?|transgenes?)\b",
                "genetic", "snp", "chromosome", "protein",
                "enzyme", "disease", "disorder", "syndrome",
                "metabol", "pharmaco", "mutation", "cancer", 
                "deficienc", "leukemia", "leukaemia", "lymphoma",
                "carcinoma", r"\bcarcinogenesis\b", "tumor", "tumour", "neoplasm", "genom",
                "heredit", "congenital", "inborn", "allele",
                r"\bdna\b", r"\brna\b"]
SKIP_WORDS = [  r"\bactors\b", r"\bactresses\b", r"\bmusicians\b",
                r"\bwriters\b", r"\bpoliticians\b", r"\bplayers\b",
                r"\bjournalists\b", r"\bscientists\b", r"\bchemists\b",
                r"\bphysicians\b", r"\btelevision\b", r"\bfilms?\b",
                r"\bnovels\b", r"\balbums\b", r"\bsongs\b", "video games",
                r"\d{4} births", r"\d{4} deaths", "living people",
                "people from", "people with", "doctors from",
                "fictional", "animal diseases"]

def main(conn, seed, crawl_limit):
    print("╔════════════════════╗")
    print("║  Crawl beginning   ║")
    print("╚════════════════════╝")

    # set up the tables and load stats from any previous crawl
    initialize(conn)
    stats = display_crawl_stats(conn)

    print(f"[+] Loaded {stats['crawl']} previously crawled pages")

    # resume from the saved queue, or start fresh from the seed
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

    # load robots.txt rules and crawl delay for the seed's site
    seed_base = get_base_url(seed)
    parser, delay = load_robots(seed_base, crawler_identity)

    # crawl until the page limit is reached or the queue is empty
    i = 0
    while i < crawl_limit:
        next = fetch_next_url(conn)
        if next is None: return

        url = next["url"]
        depth = next["depth"]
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

        # only fetch urls that robots.txt allows, attempts are counted before the request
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
                # network error: send the url to the back of the queue to retry later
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

        # only keep html pages
        content = response.headers.get("Content-Type", "").lower()

        if "text/html" not in content:
            remove_from_queue(conn, url)
            conn.commit()

            print(f"  ✗ Skipped non-HTML content")
            print()
            continue

        soup = BeautifulSoup(response.text, "html.parser")

        # find the real url of the page, wikipedia redirects show the target article under the redirect url
        canonical = soup.find("link", rel="canonical")
        if canonical is not None:
            canonical_url = urldefrag(canonical.get("href")).url
        else:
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

        # get the page's categories from wikipedia's category box
        categories = []
        category_links = soup.select("#mw-normal-catlinks li a")
        for link in category_links:
            categories.append(link.get_text())

        # off-topic pages are not saved or followed, when depth=0 always keep
        if depth > 0 and not is_on_topic(categories, TOPIC_WORDS, SKIP_WORDS):
            add_to_failed(conn, url, get_current_item(conn, url)["attempts"], "off-topic")
            remove_from_queue(conn, url)
            conn.commit()

            print(f"  ✗ Off-topic   {url}")
            print()
            continue 

        title = soup.find("h1", id="firstHeading")
        if title is None:
            title = canonical_url
        else:
            title = title.get_text().strip()

        save_page(conn, canonical_url, title, response.text)
        page_id = get_id(conn, canonical_url)

        wiki_links = get_wiki_links(soup, canonical_url)

        # record all outgoing links even when the depth limit does not allow us to follow them
        for link_url in sorted(wiki_links):
            link_id = get_id(conn, link_url)
            save_page_link(conn, page_id, link_id)

            if depth < MAX_DEPTH:
                add_to_queue(conn, link_url, depth + 1)

        remove_from_queue(conn, url)
        conn.commit()

        i += 1
        print(f"  ✓ Saved  [{i}/{crawl_limit}]")
        print()


def get_wiki_links(soup, url):
    base_length = len(WIKI_PREFIX)

    # find the article body inside Wikipedia's main content area.
    body = soup.select_one("#mw-content-text .mw-parser-output")
    if body is None: return set()

    # remove navboxes, references, and other boxe types before collecting links.
    for trash in body.select(".navbox, .reflist, .references, .mw-references-wrap, .sistersitebox"):
        trash.decompose()

    links = set()
    for tags in body.find_all("a", href=True):
        href = tags.get("href")

        # skip links to missing articles and links that perform actions
        if not href: continue
        if "redlink=1" in href or "action=" in href: continue

        link_url = urldefrag(urljoin(url, href)).url

        if not link_url.startswith(WIKI_PREFIX): continue

        title = link_url[base_length:].split("?", 1)[0]

        # skip empty titles, pages in other namespaces, and pages outside the crawlers scope.
        if not title or ":" in title or title in {"Main_Page", "UniProt", "GeneCards"}:
            continue
        if title.endswith("_(identifier)"):
            continue

        link_url = WIKI_PREFIX + title
        if link_url != url:
            links.add(link_url)

    return links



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
