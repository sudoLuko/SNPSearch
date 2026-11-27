from importlib.resources import path
from pydoc import doc
from sys import path

from bs4 import BeautifulSoup as BS, Tag
from sqlite3 import Row
from urllib.parse import urlparse


def create_document(source, page_id, url, title) -> dict:
    """Create a structured document for any page from any source"""
    return {
        "id": f"{source}:{page_id}",
        "source": source,
        "page_id": page_id,
        "url": url,
        "title": title,
        "summary": "",
        "text": "",
        "page_types": [],
        "section": "",
        "gene_symbol": "",
        "ensembl_id": "",
        "aliases": [],
        "rsids": [],
        "metadata": {}
    }


def clean_text(element: Tag) -> str:
    """Extract and normalize text from an HTML element."""
    return " ".join(element.stripped_strings)


def parse_wikipedia(row: Row, html: str) -> dict | None:
    """Wikipedia page parsing helper."""
    soup = BS(html, "html.parser")

    # get the main content container for the Wikipedia article
    article = soup.select_one("#mw-content-text > .mw-parser-output")

    if not article:
        return None

    # Remove the junk. This is noneexhaustive, please add more as discovered
    junk = [
        "script",
        "style",
        ".infobox",
        ".navbox",
        ".hatnote",
        ".reflist",
        ".mw-editsection",
        ".ambox",
        ".shortdescription",
        ".reference",
        "ol.references",
        ".toc",
        ".mw-empty-elt",
        ".mw-ref",
        ".mw-references-wrap"
    ]

    for tag in article.select(", ".join(junk)):
        tag.decompose()

    doc = create_document(
        "wikipedia",
        row["id"],
        row["url"],
        row["title"]
    )

    # Extract first full paragraph as the summary (experimentally discovered sometimes theres a bunch of empty paragraphs at the start)
    for paragraph in article.find_all("p"):
        text = clean_text(paragraph)
        if text:
            doc["summary"] = text
            break

    doc["text"] = clean_text(article)

    return doc if doc["text"] else None

    

def parse_hpa(row: Row, html: str) -> dict | None:
    """HPA page parsing helper."""
    soup = BS(html, "html.parser")
    article = soup.select_one("table.main_table")
    if not article:
        return None

    doc = create_document(
        "hpa",
        row["id"],
        row["url"],
        row["title"]
    )

    # Identify the HPA section (from url)
    path = urlparse(row["url"]).path.strip("/").split("/")
    doc["section"] = path[1].replace("+", " ") if len(path) > 1 else "summary"
    
    
    # TODO: Fix the handling of diagrams on summary pages, currently removes too much text
    # if doc["section"] == "summary":
    #     diagram = article.select_one("a.uberon")
    #     if diagram:
    #         diagram_row = diagram.find_parent("tr")
    #         if diagram_row:
    #             diagram_row.decompose()

    # same as wikipedia, any navigation or help tags or interface stuff
    junk = [
        "script",
        "style",
        "#sidemenu",
        ".helpText",
        '[id^="help_"]',
        ".help_i",
        ".anchor_offset",
        "a.button",
        ".entrez_gene_summary_textdots"
    ]

    for tag in article.select(", ".join(junk)):
        tag.decompose()

    # Get the gene summary or protein function
    for label in ["Gene summary (Entrez)", "Protein function (UniProt)"]:
        for header in article.find_all("th"):
            if clean_text(header) == label:
                value = header.find_next_sibling("td")
                if value:
                    doc["summary"] = clean_text(value)
                    break

        if doc["summary"]:
            break

    doc["text"] = clean_text(article)

    return doc if doc["text"] else None