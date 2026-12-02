import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database import PROCESSED_DB_PATH, connect, get_documents
from search import build_index


def main():
    conn = connect(PROCESSED_DB_PATH)

    idx = build_index(get_documents(conn))

    conn.close()

    print("Documents indexed:", idx.doc_count())


if __name__ == "__main__":
    main()