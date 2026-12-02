"""Collect and store HPA links- needed for PageRank calculation"""

import sys
from pathlib import Path
from urllib.parse import urljoin, urldefrag
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database import DB_PATH, connect, get_pages, get_html, save_page_link

conn = connect(DB_PATH.with_name("hpa.db"))

# Map crawled URLs to page IDs
urls = {
    page["url"]: page["id"]
    for page in get_pages(conn)
}

saved = 0

# Extract links between crawled pages
for i, page in enumerate(get_pages(conn), 1):
    soup = BeautifulSoup(get_html(page), "html.parser")

    for tag in soup.find_all("a", href=True):
        url = urldefrag(urljoin(page["url"], tag["href"])).url
        dest = urls.get(url)

        if dest and dest != page["id"]:
            saved += save_page_link(conn, page["id"], dest)

    if i % 500 == 0:
        conn.commit()
        print(f"Processed {i} pages, saved {saved} links")

conn.commit()
conn.close()

print(f"Added {saved} links")