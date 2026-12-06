from bs4 import BeautifulSoup as BS, Tag
from sqlite3 import Row
from urllib.parse import urlparse
import re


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
    text = " ".join(element.stripped_strings)
    text = re.sub(r"\(\s*\)", "", text)     # leftover empty parentheses
    text = re.sub(r"\s+([.,;:!?)])", r"\1", text)   # weird spaces before punctuation
    text = re.sub(r"\(\s+", "(", text)
    return " ".join(text.split())


def extract_wiki_gene(article: Tag, doc: dict):
    """Extract gene information from a Wikipedia infobox."""
    infobox = article.select_one('.infobox[data-mw*="Infobox_gene"]')

    if not infobox:
        return
    
    doc["page_types"].append("gene")

    
    heading = infobox.find("th")    # The first heading contians the main gene symbol
    if heading:
        doc["gene_symbol"] = clean_text(heading)

    # Extract aliases and human Ensembl ID
    for row in infobox.find_all("tr"):
        header = row.find("th", recursive=False)
        if not header:
            continue

        text = clean_text(header)
        if text == "Aliases":
            value = header.find_next_sibling("td")
            if value:
                # I really tried to clean this up :(
                gene_symbol = doc["gene_symbol"].casefold()
                for alias in clean_text(value).split(","):
                    alias = alias.strip().lower()
                    if alias and alias != gene_symbol and not alias.startswith("entrez:"):
                        doc["aliases"].append(alias)

            doc["aliases"] = list(dict.fromkeys(doc["aliases"]))
            
        elif text == "Ensembl":
            # Extract the Ensembl ID (format: ENSG followed by 11 digits incase we need to redo the gosh darn regex :(
            match = re.search(r"\bENSG\d{11}\b", clean_text(row))
            if match:
                doc["ensembl_id"] = match.group()


def extract_wiki_snp(article: Tag, doc: dict):
    """Extract SNP identifiers from the wiki infoboxes"""

    for infobox in article.select(".infobox"):
        heading = infobox.find("th")

        if not heading:
            continue

        match = re.fullmatch(r"SNP:\s*(rs\d+)",clean_text(heading),re.IGNORECASE)

        if not match:
            continue


        # Some articles have more than one SNP infobox, (variants)
        if "variant" not in doc["page_types"]:
            doc["page_types"].append("variant")

        rsid = match.group(1).lower()

        if rsid not in doc["rsids"]:
            doc["rsids"].append(rsid)

        fields = {}

        for row in infobox.find_all("tr"):
            header = row.find("th", recursive=False)
            value = row.find("td", recursive=False)

            if not header or not value:
                continue

            fields[clean_text(header)] = clean_text(value)

        doc["metadata"].setdefault("variants", {})[rsid] = fields

def extract_wiki_condition(article: Tag, doc: dict):
    if article.select_one('[data-mw*="Infobox_medical_condition"]'):
        doc["page_types"].append("condition")





def parse_wikipedia(row: Row, html: str) -> dict | None:
    """Wikipedia page parsing helper."""
    soup = BS(html, "html.parser")

    # get the main content container for the Wikipedia article
    article = soup.select_one("#mw-content-text > .mw-parser-output")

    if not article:
        return None

    doc = create_document(
        "wikipedia",
        row["id"],
        row["url"],
        row["title"]
    )

    extract_wiki_gene(article, doc)
    extract_wiki_snp(article, doc)
    extract_wiki_condition(article, doc)

    if not doc["page_types"]:
        doc["page_types"].append("other")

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
        ".mw-references-wrap",
        ".IPA",     # Wikipedia loves IPA pronunciation
        ".IPA-label",
        ".IPA-key",
        ".ext-phonos",
        '[data-mw*="IPA"]'    
    ]

    for tag in article.select(", ".join(junk)):
        tag.decompose()

    # Extract first full paragraph as the summary (experimentally discovered sometimes theres a bunch of empty paragraphs at the start)
    for paragraph in article.find_all("p"):
        text = clean_text(paragraph)
        if text:
            doc["summary"] = text
            break

    doc["text"] = clean_text(article)
    return doc if doc["text"] else None



# THis is soooooo much easier than parsing the wikipedia lol
def extract_hpa_gene(doc: dict):
    path = urlparse(doc["url"]).path.strip("/")
    match = re.match(r"^(ENSG\d{11})-([^/]+)(?:/|$)", path)

    if match:
        doc["ensembl_id"] = match.group(1)
        doc["gene_symbol"] = match.group(2)
        doc["page_types"].append("gene")


# I'd say trickier to debug than Wikipedia tables
def extract_hpa_metadata(article: Tag, doc: dict):
    for header in article.find_all("th"):
        value = header.find_next_sibling("td")

        if not value:
            continue

        label = clean_text(header)
        text = clean_text(value)

        if label and text:
            doc["metadata"].setdefault(label, text) # setdefault neccessary since later duplicates clobber it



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
    extract_hpa_gene(doc)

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

    # also remove <a> tags from HPA summary pages, HPA uses them for diagrams
    if doc["section"] == "summary":    
        junk.append("a.uberon")

    for tag in article.select(", ".join(junk)):
        tag.decompose()

    extract_hpa_metadata(article, doc)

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