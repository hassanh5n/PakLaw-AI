"""
Module: index_builder
Purpose: Embeds chunks and builds a FAISS IndexFlatIP; saves .faiss and chunks.pkl to disk.
Inputs: List of tagged chunk dicts, output directory path.
Outputs: Saved .faiss index file and chunks.pkl file.
Dependencies: sentence-transformers, faiss-cpu, numpy, pickle
"""

import os
import pickle

import faiss
import numpy as np

if __package__ == "ingestion":  # python core/ingest_public.py
    from inference import EMBEDDING_MODEL_NAME, get_embedding_backend, inference_lock
else:
    from core.inference import EMBEDDING_MODEL_NAME, get_embedding_backend, inference_lock

EMBEDDING_BATCH_SIZE = 8
EMBEDDING_WINDOW = 64


def _normalize_embeddings(embeddings: np.ndarray) -> np.ndarray:
    """Normalize vectors so IndexFlatIP behaves like cosine similarity."""
    lengths = np.linalg.norm(embeddings, axis=1, keepdims=True)
    lengths[lengths == 0.0] = 1.0
    return embeddings / lengths


def _embed_window(model, chunks):
    # Group similar lengths to reduce padding without holding the inference
    # lock for a whole window. Scatter back into original FAISS row order.
    order = sorted(range(len(chunks)), key=lambda i: len(chunks[i]["text"]), reverse=True)
    vectors = None
    for start in range(0, len(order), EMBEDDING_BATCH_SIZE):
        positions = order[start:start + EMBEDDING_BATCH_SIZE]
        texts = [chunks[i]["text"] for i in positions]
        with inference_lock:
            try:
                encoded = model.encode(texts, batch_size=EMBEDDING_BATCH_SIZE,
                                       show_progress_bar=False, normalize_embeddings=True)
            except TypeError:
                encoded = model.encode(texts)
        batch = np.asarray(encoded, dtype="float32")
        if batch.ndim != 2 or len(batch) != len(positions):
            raise ValueError("Incomplete embedding batch.")
        if vectors is None:
            vectors = np.empty((len(chunks), batch.shape[1]), dtype="float32")
        if batch.shape[1] != vectors.shape[1]:
            raise ValueError("Inconsistent embedding dimensions.")
        vectors[positions] = _normalize_embeddings(batch)
    return vectors


def build_faiss_index(
    chunks: list[dict],
    output_dir: str,
    index_name: str,
) -> None:
    """Embed chunks, build a FAISS inner-product index, and persist chunk metadata."""
    os.makedirs(output_dir, exist_ok=True)

    if not chunks:
        raise ValueError("Cannot index an empty corpus.")
    model = get_embedding_backend()
    index = None
    for start in range(0, len(chunks), EMBEDDING_WINDOW):
        embeddings = _embed_window(model, chunks[start:start + EMBEDDING_WINDOW])
        if index is None:
            index = faiss.IndexFlatIP(embeddings.shape[1])
        if embeddings.shape[1] != index.d:
            raise ValueError("Inconsistent embedding dimensions.")
        index.add(embeddings)

    faiss_path = os.path.join(output_dir, f"{index_name}.faiss")
    faiss.write_index(index, faiss_path)
    print(f"Saved FAISS index -> {faiss_path}  ({index.ntotal} vectors)")

    chunks_path = os.path.join(output_dir, f"{index_name}_chunks.pkl")
    with open(chunks_path, "wb") as f:
        pickle.dump(chunks, f)
    print(f"Saved chunks     -> {chunks_path}  ({len(chunks)} chunks)")
