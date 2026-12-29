"""Optional offline parity checks against the Step 6 arithmetic and batch size."""
import argparse
import pickle
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import faiss
import numpy as np

from core.compact_bm25 import CompactBM25
from core.ingest_private import _extract
from core.ingestion.index_builder import build_faiss_index, get_embedding_backend
from core.retriever import _build_query_variants
from evaluation import CONTROLS, EVAL_CASES
from tools.profile_runtime import synthetic_pdf


def verify_bm25():
    with open("indexes/public/pakistan_law_public_bm25.pkl", "rb") as stream:
        original = pickle.load(stream)
    compact = CompactBM25(original)
    queries = [case["query"] for case in EVAL_CASES] + [q for _, q in CONTROLS]
    count = 0
    for query in queries:
        for variant in _build_query_variants(query, expand=False):
            tokens = variant.lower().split()
            np.testing.assert_array_equal(compact.get_scores(tokens), original.get_scores(tokens))
            count += 1
    print(count, "variants,", count * original.corpus_size, "identical scores,", len(compact.idf), "terms")


def time_batches(model, texts):
    """Rotate three candidate batching strategies using one warmed encoder."""
    def encode(batch, window):
        return np.vstack([model.encode(texts[i:i + window], batch_size=batch,
                                       normalize_embeddings=True, show_progress_bar=False)
                          for i in range(0, len(texts), window)])

    reference = encode(64, len(texts))
    modes = [(64, len(texts)), (8, 8), (8, 64)]
    for i in range(len(modes)):
        for batch, window in modes[i:] + modes[:i]:
            start = perf_counter()
            vectors = encode(batch, window)
            ms = round(1000 * (perf_counter() - start), 2)
            np.testing.assert_allclose(vectors, reference, atol=1e-5, rtol=0)
            print(dict(batch=batch, window=window, ms=ms))


def verify_vectors(timings=False):
    with TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "firm.pdf"
        pdf.write_bytes(synthetic_pdf("Amber", 72))
        chunks = _extract(pdf, "north", "firm")
        model = get_embedding_backend()
        texts = [c["text"] for c in chunks]
        if timings:
            time_batches(model, texts)
        old = model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
        old = np.asarray(old, dtype="float32")
        old /= np.linalg.norm(old, axis=1, keepdims=True)
        build_faiss_index(chunks, tmp, "probe")
        index = faiss.read_index(str(Path(tmp) / "probe.faiss"))
        new = index.reconstruct_n(0, index.ntotal)
        np.testing.assert_allclose(new, old, atol=1e-5, rtol=0)
        print(old.shape, "max absolute difference", np.abs(new - old).max(),
              "minimum dot product", np.min(np.sum(old * new, axis=1)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timings", action="store_true")
    args = parser.parse_args()
    verify_bm25()
    verify_vectors(args.timings)
