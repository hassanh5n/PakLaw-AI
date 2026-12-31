"""
Module: ingest_public
Purpose: Orchestrates the full ingestion pipeline for all public law PDFs.
Inputs: PDF files in /data/public/.
Outputs: FAISS index + chunks.pkl + bm25.pkl saved to /indexes/public/.
Dependencies: ingestion/*, build_bm25
"""

import os
from tqdm import tqdm

if __package__:
    from .ingestion.pipeline import pdf_chunks
    from .ingestion.index_builder import build_faiss_index
    from .build_bm25 import build_bm25_index
else:  # Script execution and the backend's CORE_DIR import path.
    from ingestion.pipeline import pdf_chunks
    from ingestion.index_builder import build_faiss_index
    from build_bm25 import build_bm25_index

DATA_DIR   = "data/public"
OUTPUT_DIR = "indexes/public"
INDEX_NAME = "pakistan_law_public"


def ingest_all_public_pdfs() -> None:
    pdf_files = sorted(f for f in os.listdir(DATA_DIR) if f.lower().endswith(".pdf"))

    if not pdf_files:
        print(f"No PDF files found in '{DATA_DIR}'. Add your law PDFs and re-run.")
        return

    print(f"Found {len(pdf_files)} PDF(s) in {DATA_DIR}/\n")

    all_chunks = []

    for filename in tqdm(pdf_files, desc="Ingesting PDFs"):
        pdf_path = os.path.join(DATA_DIR, filename)

        tagged = pdf_chunks(pdf_path)
        if not tagged:
            print(f"  [SKIP] {filename} has no usable text")
            continue

        all_chunks.extend(tagged)
        scans = {n for row in tagged for n in row.get("ocr_pages", [])}
        print(f"  [OK]   {filename} → {len(tagged)} chunks, {len(scans)} OCR pages")

    if not all_chunks:
        print("No chunks produced. Check your PDFs.")
        return

    print(f"\nTotal chunks: {len(all_chunks)}")

    # Build FAISS index (embeddings + vectors)
    build_faiss_index(all_chunks, OUTPUT_DIR, INDEX_NAME)

    # Build BM25 index from the same chunks.pkl
    chunks_pkl = os.path.join(OUTPUT_DIR, f"{INDEX_NAME}_chunks.pkl")
    build_bm25_index(chunks_pkl, OUTPUT_DIR, INDEX_NAME)

    print("\nIngestion complete. Indexes saved to:", OUTPUT_DIR)


if __name__ == "__main__":
    ingest_all_public_pdfs()
