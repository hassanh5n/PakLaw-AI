"""Verify trusted local artifacts with python -m tests.verify_public_index."""

from collections import Counter
from pathlib import Path
import pickle
import sys

import faiss
import numpy as np

from core.ingestion.cleaner import clean_page
from core.ingestion.extractor import extract_text_from_pdf
from core.ingestion.pipeline import document_chunks
from evaluation import EVAL_CASES, resolve_cases


def verify(directory: Path):
    stem = "pakistan_law_public"
    with (directory / f"{stem}_chunks.pkl").open("rb") as file:
        chunks = pickle.load(file)
    with (directory / f"{stem}_bm25.pkl").open("rb") as file:
        bm25 = pickle.load(file)
    index = faiss.read_index(str(directory / f"{stem}.faiss"))
    if not index.ntotal == len(chunks) == bm25.corpus_size:
        raise ValueError("Index counts disagree")
    vectors = index.reconstruct_n(0, index.ntotal)
    if index.d != 384 or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5):
        raise ValueError("Unexpected vector dimensions or normalization")

    offset = 0
    for pdf in sorted(Path("data/public").glob("*.pdf")):
        ocr_pages = set()
        pages = extract_text_from_pdf(pdf, ocr_pages=ocr_pages)
        cleaned = {n: clean_page(text, pdf.name) for n, text in pages}
        fresh = document_chunks(pages, pdf.name, ocr_pages=ocr_pages)
        if not fresh or fresh != chunks[offset:offset + len(fresh)]:
            raise ValueError(f"{pdf.name} is missing, changed or out of order")
        for i, row in enumerate(fresh, offset):
            lo, hi = row["page_start"], row["page_end"]
            if lo not in cleaned or hi not in cleaned or lo > hi:
                raise ValueError(f"Invalid page range for {row['chunk_id']}")
            source = "\n".join(cleaned[n] for n in range(lo, hi + 1) if cleaned.get(n))
            body = row["text"].removeprefix(row["context"] + "\n")
            if not body or body not in source:
                raise ValueError(f"Excerpt absent from {pdf.name} pages {lo}-{hi}")
            if Counter(row["text"].lower().split()) != bm25.doc_freqs[i]:
                raise ValueError(f"BM25 row {i} does not match passage")
        offset += len(fresh)
        print(pdf.name, len(fresh), "passages,", len({c["law_title"] for c in fresh}), "titles")

    if offset != len(chunks):
        raise ValueError("Unexpected extra indexed documents")
    # Require evidence in the original passage, independent of search prefixes.
    bodies = [{**c, "text": c["text"].removeprefix(c["context"] + "\n")} for c in chunks]
    cases = resolve_cases(EVAL_CASES, bodies)
    if cases != resolve_cases(EVAL_CASES, chunks):
        raise ValueError("Search prefix changed an evidence judgment")
    print(len(chunks), "verified passages,", sum(bool(c["section_hint"]) for c in chunks),
          "section hints,", len(cases), "resolved questions")


if __name__ == "__main__":
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("indexes/public"))
