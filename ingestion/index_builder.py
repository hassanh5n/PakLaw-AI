"""Use the same bounded embedding batches as the backend."""

from core.ingestion.index_builder import (
    EMBEDDING_MODEL_NAME,
    build_faiss_index,
    get_embedding_backend,
)
