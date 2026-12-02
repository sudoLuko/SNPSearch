import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database import (
    DB_PATH, PROCESSED_DB_PATH, connect,
    get_graph, save_pagerank
)

from pagerank import (
    build_adjacency_matrix,
    normalize_matrix,
    calculate_pagerank,
    normalize_scores
)

processed = connect(PROCESSED_DB_PATH)

for source, path in [
    ("wikipedia", DB_PATH),
    ("hpa", DB_PATH.with_name("hpa.db"))
]:
    print(f"\nRanking {source}")

    conn = connect(path)
    pages, links = get_graph(conn)

    A = build_adjacency_matrix(pages, links)
    P, dangling = normalize_matrix(A)
    scores = normalize_scores(calculate_pagerank(P, dangling))

    save_pagerank(processed, [
        (f"{source}:{page['id']}", float(score))
        for page, score in zip(pages, scores)
    ])

    conn.close()
    print(f"Saved {len(scores)} scores")

processed.close()