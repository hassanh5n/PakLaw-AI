"""Process-wide transformer instances and a shared CPU inference budget."""
from functools import lru_cache
from threading import RLock

EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# A concurrent cache miss can construct two models. Acquire before the cached
# call, also when called inside an inference section. Never wait on a vault here.
inference_lock = RLock()


@lru_cache(maxsize=2)
def _load(name):
    try:
        from sentence_transformers import CrossEncoder, SentenceTransformer
    except ImportError as exc:
        raise RuntimeError("Install sentence-transformers for retrieval and ingestion.") from exc

    constructor = SentenceTransformer if name == EMBEDDING_MODEL_NAME else CrossEncoder
    try:
        return constructor(name, local_files_only=True)
    except Exception:
        try:
            return constructor(name)
        except Exception as exc:
            raise RuntimeError(f"Failed to load model {name}: {exc}") from exc


def get_embedding_backend():
    with inference_lock:
        return _load(EMBEDDING_MODEL_NAME)


def get_reranker_backend():
    with inference_lock:
        return _load(RERANKER_MODEL_NAME)
