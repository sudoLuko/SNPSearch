# SNPSearch

Built by [Luke Olson](https://github.com/sudoLuko) and [Emma Eccles](https://github.com/ecclesemma)

SNPSearch lets you search for genes and single-nucleotide polymorphisms (SNPs) by keyword or identifier. We indexed **100,002 pages** from Wikipedia and the Human Protein Atlas (HPA). The two collections share **12,550 Ensembl gene IDs**.

<img src="docs/demo.gif" width="800" alt="Searching SNPSearch for anandamide, looking up the FAAH gene, switching to light mode, and opening the rs324420 variant panel">

[Watch the 20-second demo (MP4)](docs/SNPSearch-demo.mp4) · From a keyword (`anandamide`) to a gene (`FAAH`) and a variant (`rs324420`).

## Example searches

| Search | Result in the original index |
| --- | --- |
| `bitter taste` | Finds taste receptor genes including TAS2R10 and TAS2R5. |
| `BRCA1` | The [gene panel](screenshots/gene-knowledge-panel.png) pairs Wikipedia’s summary with tissue specificity data from HPA using the shared Ensembl ID. |
| `rs324420` | Opens a [SNP panel](screenshots/snp-knowledge-panel.png) with the gene, variant names, chromosome, and region. |
| [Advanced search](screenshots/advanced-search.png) for gene `BRCA1`, source **HPA**, section **Tissue** | Returns a single page on tissue expression for BRCA1. |

The original index supports panels for 20 distinct SNP identifiers. Other SNP identifiers can still match article text.

### Advanced search

Filtering `bitter taste` by **Gene** and **Wikipedia** narrows 667 matches to 65. The first result is `TAS2R10`. A second search uses that gene symbol with **HPA** as the source and **Summary** as the section to find its protein expression summary.

<img src="docs/advanced-search.gif" width="800" alt="Filtering Wikipedia gene articles for bitter taste, then looking up the TAS2R10 protein expression summary in the Human Protein Atlas">

[Watch the 25-second advanced search demo (MP4)](docs/SNPSearch-advanced.mp4)

## How it works

1. **Crawling** — The [Wikipedia crawler](src/crawler.py) follows article links and filters pages by category. Ensembl IDs from Wikipedia infoboxes seed the [HPA crawler](src/hpa_crawler.py). Both save compressed HTML, links, and pending URLs in [SQLite](src/database.py) so they can resume after an interruption.
2. **Indexing** — The [parser](src/parser.py) converts 27,157 Wikipedia articles and 72,845 HPA pages into a common document format. [Whoosh](src/search.py) indexes identifiers separately from article text so exact matches can carry more weight.
3. **Ranking** — Wikipedia articles link across topics, while HPA pages often link to sections for the same gene. We compute [PageRank](src/pagerank.py) separately for each source and divide each score by that source’s mean. At query time, we add `ln(1 + normalized PageRank)` to the BM25F score.
4. **Results** — The [Flask app](src/app.py) shows ten results per page and uses exact matches on gene symbols, Ensembl IDs, and SNP identifiers to build knowledge panels.

## Contributors

We built SNPSearch for CS 454 (Information Retrieval) at Washington State University Vancouver in Fall 2026. This repository preserves the submitted source code.

- **Luke Olson** ([@sudoLuko](https://github.com/sudoLuko)) built the Wikipedia and HPA crawlers, coordinated the two crawls, and implemented the SQLite queue and raw page storage. He built the Flask interface and connected search, filters, knowledge panels, and pagination to the backend.
- **Emma Eccles** ([@ecclesemma](https://github.com/ecclesemma)) built the parsers and linked records across both sources using Ensembl IDs. She implemented Whoosh indexing, PageRank scoring, advanced search filters, and knowledge panel lookups. She also built the DNA loading animation and kept search terms visible on the results page.

## Running locally

**This repository excludes the databases and index.** Flask needs `data/processed.db` and a matching Whoosh index in `data/index/` to serve searches.

Run these commands from the repository root. We verified the app with Python 3.15 on macOS.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If you have `data/processed.db` with PageRank scores but no index, run `python src/scripts/index.py`.

<details>
<summary>Build from a new or existing crawl</summary>

The pipeline reads Wikipedia pages from `data/database.db` and HPA pages from `data/hpa.db`.

If you already have both files, skip the crawl. Otherwise, the [crawl runner](src/scripts/run.py) can create them. It makes live requests and uses the original project contact in the User-Agent header, so use your own contact information for a new crawl. The pages you collect will differ from the original dataset.

```sh
PYTHONPATH="$PWD/src" python src/scripts/run.py
```

Once both databases are populated, parse the pages, extract HPA links, calculate PageRank, and build the index.

```sh
python src/scripts/parse.py --all
python src/scripts/add_hpa_links.py
python src/scripts/rank.py
python src/scripts/index.py
```

</details>

Start Flask and open [localhost:5001](http://localhost:5001).

```sh
python -m flask --app src/app.py run --port 5001
```
