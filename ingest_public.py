"""Run the same public ingestion as the production backend."""

from core.ingest_public import ingest_all_public_pdfs


if __name__ == "__main__":
    ingest_all_public_pdfs()
