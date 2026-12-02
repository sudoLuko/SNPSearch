"""
TODO:
    - connect frontend to Whoosh and database
    - replace sample results and panels with data from search() for /search and /advanced routes
    - handle blank searches and no matches
    - make /advanced form inputs into search filters
    - pass results, panel data, and page numbers to Jinja
"""

from flask import Flask, render_template, request, url_for

# sample results to use until the search index is connected
SAMPLE_RESULTS = {
    "mthfr": [
        {
            "title": "MTHFR",
            "summary": "Wikipedia’s overview of the MTHFR gene and the enzyme it encodes.",
            "url": "https://en.wikipedia.org/wiki/Methylenetetrahydrofolate_reductase",
        },
        {
            "title": "MTHFR in the Human Protein Atlas",
            "summary": "An overview of MTHFR protein expression and localization.",
            "url": "https://www.proteinatlas.org/ENSG00000177000-MTHFR",
        },
        {
            "title": "MTHFR tissue expression",
            "summary": "Human Protein Atlas data on MTHFR expression across human tissues.",
            "url": "https://www.proteinatlas.org/ENSG00000177000-MTHFR/tissue",
        },
        {
            "title": "MTHFR subcellular localization",
            "summary": "Human Protein Atlas information on where MTHFR is detected within cells.",
            "url": "https://www.proteinatlas.org/ENSG00000177000-MTHFR/subcellular",
        },
        {
            "title": "rs1801133",
            "summary": "Wikipedia’s entry for rs1801133, a variant in the MTHFR gene.",
            "url": "https://en.wikipedia.org/wiki/Rs1801133",
        },
    ]
}

# sample knowledge panel for mthfr searches
SAMPLE_PANELS = {
    "mthfr": {
        "title": "MTHFR",
        "summary": "MTHFR encodes an enzyme involved in folate metabolism.",
        "facts": [
            ("Ensembl ID", "ENSG00000177000"),
            ("Tissue expression", "Low tissue specificity"),
            ("Main protein location", "Cell junctions"),
        ],
        "sources": [
            ("Wikipedia", "https://en.wikipedia.org/wiki/Methylenetetrahydrofolate_reductase"),
            ("Human Protein Atlas", "https://www.proteinatlas.org/ENSG00000177000-MTHFR"),
        ],
    }
}

app = Flask(__name__)

# render the page in light or dark mode
def render_page(template_name, query=None, results=None, panel=None):
    if request.args.get("theme") == "light":
        theme = "light"
        next_theme = "dark"
    else:
        theme = "dark"
        next_theme = "light"

    theme_url = url_for(request.endpoint, query=query, theme=next_theme)
    return render_template(
        template_name,
        query=query,
        results=results,
        panel=panel,
        theme=theme,
        theme_url=theme_url,
    )


# default route, return search page and await for user request
@app.get("/")
def home():
    return render_page("index.html")


# advanced search form preview
@app.get("/advanced")
def advanced():
    return render_page("advanced.html")


# results page with sample matches and an optional knowledge panel
@app.get("/search")
def search():
    query = request.args.get("query", "").strip()
    key = query.casefold()
    results = SAMPLE_RESULTS.get(key, [])
    panel = SAMPLE_PANELS.get(key)
    return render_page("results.html", query=query, results=results, panel=panel)
