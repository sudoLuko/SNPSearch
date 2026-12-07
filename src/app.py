from search import INDEX_PATH

from flask import Flask, render_template, request, url_for, redirect
from search import search, lookup_panel
from whoosh import index
import requests


idx = index.open_dir(INDEX_PATH)
app = Flask(__name__)

# render a page with the current theme selected, each route calls this instead of render_template
def render_page(template_name, query=None, 
                results=None, panel=None, 
                page=None, pages=None, 
                total=None, search_params = None,
                reason = None, title = None,
                message = None):
    if request.args.get("theme") == "light":
        theme = "light"
        next_theme = "dark"
    else:
        theme = "dark"
        next_theme = "light"

    if search_params == None: search_params = {}

    # build the link that will switch the theme then reload the same page
    theme_url = url_for(request.endpoint, **search_params, theme=next_theme, page=page)
    return render_template(
        template_name,
        query=query,
        results=results,
        panel=panel,
        page=page,
        pages=pages,
        total=total,
        search_params=search_params,
        reason=reason,
        title=title,
        theme=theme,
        theme_url=theme_url,
    )


# default route, return search page and await for user request
@app.get("/")
def home():
    return render_page("index.html")


# route to advanced search page
@app.get("/advanced")
def advanced():
    return render_page("advanced.html")

# handle a search from the search bar
# read passed args and use search() for both basic and advanced searches
@app.get("/search")
def searchfor():
    # read args for normal query
    query = request.args.get("query", "").strip()      
    page = request.args.get("page", 1, type=int)

    # read args for advanced query
    page_type = request.args.get("page_types", "")   
    source = request.args.get("source", "")
    section = request.args.get("section", "")
    identifier = request.args.get("identifier", "").strip()
    lower_identifier = identifier.lower()

    # match the identifier with the correct index field
    if identifier.startswith("ensg") or lower_identifier.startswith("ensg"): 
        id_field = "ensembl_id"
    elif (identifier.startswith("rs") or lower_identifier.startswith("rs")) and lower_identifier[2:].isdigit():
        id_field = "rsids"
    else:
        id_field = "gene_symbol"

    # filters for search() on index
    filters = {"page_types": page_type, "source": source, 
               "section": section, id_field: lower_identifier}

    # search parameters for passing to render_page
    search_params = {"query": query, "page_types": page_type, 
                     "source": source, "section": section, 
                     "identifier": lower_identifier}

    if page <= 0: page = 1

    # if the query is empty and the filters dict is empty, return "No results found."
    if (query == "" and filters["page_types"] == "" and filters["source"] == "" and filters["section"] == "" and filters[id_field] == ""):
        return render_page("results.html", query=query, search_params=search_params)

    found = search(idx, query, page=page, filters=filters)      # search the index for the query
    panel = lookup_panel(idx, query)                            # either return a panel or None
   
    return render_page("results.html", query=query, 
                       results=found["results"], panel=panel, 
                       page=found["page"], pages=found["pages"], 
                       total=found["total"], search_params=search_params)

# ensure that the link's source can be accessed then redirect()
@app.get("/go")
def go():
    doc_id = request.args.get("id", "").strip()
    params = {"id": doc_id}

    # use index.searcher to find document with matching doc_id
    with idx.searcher() as searcher:
        doc = searcher.document(id=doc_id)

    # handle cases where there is no document with the doc_id or the document has no source link 
    if doc is None: 
        return render_page("unavailable.html", search_params=params, reason="no result with that id exists")
    elif not doc.get("url"):
        return render_page("unavailable.html", search_params=params, reason=f"no url is connected to the document {doc_id}", title=doc.get("title"))
    
    url = doc.get("url")
    headers = {"User-Agent": "CS454_Final_StudentBot/1.0(luke.olson1@wsu.edu)"}
    
    # send a request to the source url and wait for response, render unavailable.html on exception
    try:
        response = requests.get(url=url, headers=headers, timeout=3, allow_redirects=True)
    except requests.RequestException:
        return render_page("unavailable.html", search_params=params, reason="the source site did not respond", title=doc.get("title"))

    # if the status_code is okay then redirect to the url otherwise render unavailable.html
    if response.ok:
        return redirect(location=url)
    else:
        return render_page("unavailable.html", search_params=params, reason=f"the source site returned error code {response.status_code}", title=doc.get("title"))
