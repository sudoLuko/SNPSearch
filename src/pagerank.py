# Adapted from Eccles CS454 HW implementation of PageRank

import numpy as np
from scipy.sparse import csr_matrix

DAMPING = 0.9
ITERATIONS = 20


def build_adjacency_matrix(pages, links):
    page_index = {
        page["id"]: i
        for i, page in enumerate(pages)
    }

    rows = []
    cols = []

    for src, dst in links:
        if src in page_index and dst in page_index:
            rows.append(page_index[src])
            cols.append(page_index[dst])

    N = len(pages)

    return csr_matrix(
        (np.ones(len(rows)), (rows, cols)),
        shape=(N, N)
    )


def normalize_matrix(A):
    row_sums = np.asarray(A.sum(axis=1)).ravel()
    dangling = row_sums == 0

    row_sums[dangling] = 1

    P = A.multiply(1 / row_sums[:, None]).tocsr()

    return P, dangling


def calculate_pagerank(P, dangling, iterations=ITERATIONS):
    N = P.shape[0]
    r = np.full(N, 1 / N)

    for i in range(iterations):
        r_new = (
            DAMPING * (P.T @ r + r[dangling].sum() / N)
            + (1 - DAMPING) / N
        )

        delta = np.sum(np.abs(r_new - r))
        print(f"Iteration {i + 1}: delta = {delta:.10f}")

        r = r_new

    return r

# The raw HPA and Wikipedia scores aren't directly comparabe
def normalize_scores(scores):
    return scores / scores.mean()