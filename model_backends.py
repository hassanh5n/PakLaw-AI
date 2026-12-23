"""Lazy, process-wide model instances shared by search and document ingestion."""

import os
from functools import cache
from threading import Lock


EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# A cache alone can run the same constructor twice on concurrent first calls.
# Lock around the lookup, leaving inference and the other model independent.
_embedding_lock = Lock()
_reranker_lock = Lock()


@cache
def _load_model(class_name: str, model_name: str):
    # Importing transformers also loads PyTorch. Keep it off the page startup path.
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
    try:
        import sentence_transformers
    except ImportError as exc:
        raise RuntimeError("Install requirements.txt to load search models.") from exc

    constructor = getattr(sentence_transformers, class_name)
    try:
        return constructor(model_name, local_files_only=True)
    except OSError:
        try:
            return constructor(model_name)
        except Exception as exc:
            raise RuntimeError(f"Failed to load {model_name}: {exc}") from exc


def get_embedding_backend():
    with _embedding_lock:
        return _load_model("SentenceTransformer", EMBEDDING_MODEL_NAME)


def get_reranker_backend():
    with _reranker_lock:
        return _load_model("CrossEncoder", RERANKER_MODEL_NAME)
