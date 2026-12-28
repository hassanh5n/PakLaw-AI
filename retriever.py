"""Compatibility entry points for the Streamlit client. See core.retriever."""

from core.retriever import (
    confidence_for,
    expand_query,
    get_accessible_corpora,
    get_embedding_backend,
    get_reranker_backend,
    retrieve_bm25_only,
    retrieve_chunks,
)
