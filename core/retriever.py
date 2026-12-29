"""
Module: retriever
Purpose: Full hybrid retrieval pipeline with query expansion, FAISS, BM25, access filtering, and re-ranking.
Inputs: Query string, user role, firm_id, and optional corpus routing arguments.
Outputs: Top-ranked, access-filtered chunk dicts.
Dependencies: faiss-cpu, rank-bm25, sentence-transformers
"""

from __future__ import annotations

import json
import math
import os
import pickle
import re
from typing import Iterable
from functools import lru_cache

import faiss
import numpy as np

from core.firm_paths import VaultUnavailable, firm_directory, locked_vault
from core.provisions import ProvisionLookup, body, citations

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")

try:
    from huggingface_hub.utils import disable_progress_bars

    disable_progress_bars()
except Exception:
    pass

try:
    from transformers.utils import logging as transformers_logging

    transformers_logging.set_verbosity_error()
except Exception:
    pass


PUBLIC_INDEX_NAME = "pakistan_law_public"
FIRM_INDEX_PREFIX = "firm_"
DEFAULT_INDEX_ROOT = "indexes"
FAISS_TOP_K = 25
BM25_TOP_K = 25
RERANK_TOP_K = 12
QUERY_VARIANT_LIMIT = 6
EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# These are raw ms-marco logits. Recheck the validation set when changing models.
RERANK_BUDGET = 12
MIN_LOGIT = -4.0
MIN_ANSWER_LOGIT = 1.0

_LEGAL_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "be",
    "by",
    "for",
    "from",
    "how",
    "in",
    "into",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "to",
    "under",
    "what",
    "when",
    "which",
    "who",
    "with",
    "without",
}


def _dedupe_preserve_order(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []

    for item in items:
        candidate = item.strip()
        if not candidate:
            continue
        key = candidate.casefold()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(candidate)

    return deduped


def _normalize_query_text(query: str) -> str:
    """Normalize a query into a cleaner lexical search string."""

    cleaned = re.sub(r"[^\w\s]", " ", query.lower())
    return " ".join(cleaned.split())


def _strip_stopwords(query: str) -> str:
    """Drop common filler words to create a recall-friendly variant."""

    tokens = [token for token in _normalize_query_text(query).split() if token not in _LEGAL_STOPWORDS]
    return " ".join(tokens)


def expand_query(
    query: str,
    api_key: str | None = None,
    model: str = "llama-3.1-8b-instant",
) -> list[str]:
    """Expand a query into the original text plus model-provided alternate phrasings."""

    cleaned_query = query.strip()
    if not cleaned_query:
        return []

    resolved_api_key = api_key or os.getenv("GROQ_API_KEY")
    if not resolved_api_key:
        return [cleaned_query]

    try:
        from groq import Groq

        client = Groq(api_key=resolved_api_key)
        response = client.chat.completions.create(
            model=model,
            temperature=0.2,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You rewrite legal research queries for Pakistani law search. "
                        "Return exactly three alternative phrasings of the user's query. "
                        "Do not answer the question, do not add explanations, and keep meaning unchanged. "
                        "Return only a JSON array of three strings."
                    ),
                },
                {"role": "user", "content": cleaned_query},
            ],
        )
        raw_text = response.choices[0].message.content or ""
        parsed = json.loads(raw_text)
        if not isinstance(parsed, list):
            return [cleaned_query]
        variants = [str(item) for item in parsed if str(item).strip()]
        return _dedupe_preserve_order([cleaned_query, *variants])[:QUERY_VARIANT_LIMIT]
    except Exception:
        return [cleaned_query]


def _build_query_variants(query: str, expand: bool = True) -> list[str]:
    """Create a small set of high-recall query variants for retrieval."""

    variants = [query.strip()]
    normalized = _normalize_query_text(query)
    if normalized and normalized not in variants:
        variants.append(normalized)

    compressed = _strip_stopwords(query)
    if compressed and compressed not in variants:
        variants.append(compressed)

    if expand:
        variants.extend(expand_query(query))

    return _dedupe_preserve_order(variants)[:QUERY_VARIANT_LIMIT]


@lru_cache(maxsize=1)
def get_embedding_backend():
    """Load the transformer embedding model required for query embedding."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers is required for retrieval. Install requirements.txt before running search."
        ) from exc

    try:
        return SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
    except Exception as exc:
        try:
            return SentenceTransformer(EMBEDDING_MODEL_NAME)
        except Exception as fallback_exc:
            raise RuntimeError(f"Failed to load embedding model {EMBEDDING_MODEL_NAME}: {fallback_exc}") from fallback_exc


@lru_cache(maxsize=1)
def get_reranker_backend():
    """Load the transformer cross-encoder required for reranking."""
    try:
        from sentence_transformers import CrossEncoder
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers is required for reranking. Install requirements.txt before running search."
        ) from exc

    try:
        return CrossEncoder(RERANKER_MODEL_NAME, local_files_only=True)
    except Exception as exc:
        try:
            return CrossEncoder(RERANKER_MODEL_NAME)
        except Exception as fallback_exc:
            raise RuntimeError(f"Failed to load reranker model {RERANKER_MODEL_NAME}: {fallback_exc}") from fallback_exc


def _normalize_text(text: str) -> str:
    return " ".join(text.lower().split())


def _tokenize_query(query: str) -> list[str]:
    return query.lower().split()


def _dedupe_by_chunk_id(items: Iterable[dict]) -> list[dict]:
    best_by_id: dict[str, dict] = {}

    for item in items:
        chunk_id = item.get("chunk_id")
        if not chunk_id:
            continue

        current = best_by_id.get(chunk_id)
        if current is None or item.get("combined_score", float("-inf")) > current.get("combined_score", float("-inf")):
            best_by_id[chunk_id] = item

    return sorted(best_by_id.values(), key=lambda record: record.get("combined_score", float("-inf")), reverse=True)


def _corpus_base_dir(index_root: str, corpus: str, firm_id: str | None = None) -> str:
    if corpus == "public":
        return os.path.join(index_root, "public")
    if corpus == "firm":
        if not firm_id:
            raise ValueError("firm_id is required for firm corpus retrieval")
        return str(firm_directory(index_root, firm_id))
    raise ValueError(f"Unsupported corpus: {corpus}")


def _index_name(corpus: str, firm_id: str | None = None) -> str:
    if corpus == "public":
        return PUBLIC_INDEX_NAME
    if corpus == "firm":
        if not firm_id:
            raise ValueError("firm_id is required for firm corpus retrieval")
        return f"{FIRM_INDEX_PREFIX}{firm_id}"
    raise ValueError(f"Unsupported corpus: {corpus}")


def _load_pickle(file_path: str):
    with open(file_path, "rb") as handle:
        return pickle.load(handle)


class EmptyVault(FileNotFoundError):
    pass


def _load_corpus_assets(index_root: str, corpus: str, firm_id: str | None = None):
    if corpus == "public":
        return _read_assets(_corpus_base_dir(index_root, corpus), corpus, None, "")
    if corpus != "firm":
        raise ValueError("Unsupported corpus")
    with locked_vault(index_root, firm_id) as folder:
        marker = folder / ".revision"
        if not marker.exists() and not any(folder.glob("firm_*")):
            raise EmptyVault("No PDFs have been indexed for this firm.")
        revision = marker.read_text("ascii") if marker.exists() else "legacy"
        try:
            return _read_assets(str(folder), corpus, firm_id, revision)
        except (OSError, RuntimeError, pickle.UnpicklingError, EOFError) as exc:
            raise VaultUnavailable("Unable to load firm index.") from exc


@lru_cache(maxsize=16)
def _read_assets(base_dir, corpus, firm_id, revision):
    # Revision is part of the cache key, including in other worker processes.
    index_name = _index_name(corpus, firm_id)

    faiss_path = os.path.join(base_dir, f"{index_name}.faiss")
    chunks_path = os.path.join(base_dir, f"{index_name}_chunks.pkl")
    bm25_path = os.path.join(base_dir, f"{index_name}_bm25.pkl")

    if not os.path.exists(faiss_path):
        raise FileNotFoundError(f"Missing FAISS index: {faiss_path}")
    if not os.path.exists(chunks_path):
        raise FileNotFoundError(f"Missing chunk metadata: {chunks_path}")
    if not os.path.exists(bm25_path):
        raise FileNotFoundError(f"Missing BM25 index: {bm25_path}")

    index = faiss.read_index(faiss_path)
    chunks = _load_pickle(chunks_path)
    bm25 = _load_pickle(bm25_path)

    if not index.ntotal == len(chunks) == bm25.corpus_size:
        raise VaultUnavailable("Index counts disagree.")
    return index, chunks, bm25


def _embed_query(query: str) -> np.ndarray:
    model = get_embedding_backend()
    try:
        embedding = model.encode([query], normalize_embeddings=True)
    except TypeError:
        embedding = model.encode([query])
    return np.asarray(embedding, dtype="float32")


def _faiss_hits(query: str, index, chunks: list[dict], corpus: str, firm_id: str | None, top_k: int = FAISS_TOP_K) -> list[dict]:
    query_vector = _embed_query(query)
    scores, indices = index.search(query_vector, top_k)
    hits: list[dict] = []

    for score, index_id in zip(scores[0], indices[0]):
        if index_id < 0 or index_id >= len(chunks):
            continue

        chunk = dict(chunks[index_id])
        chunk.update(
            {
                "corpus": corpus,
                "_position": int(index_id),
                "index_firm_id": firm_id,
                "faiss_score": float(score),
                "bm25_score": chunk.get("bm25_score"),
                "combined_score": float(score),
                "retrieval_method": "faiss",
            }
        )
        hits.append(chunk)

    return hits


def _bm25_hits(query: str, bm25, chunks: list[dict], corpus: str, firm_id: str | None, top_k: int = BM25_TOP_K) -> list[dict]:
    tokens = _tokenize_query(query)
    scores = np.asarray(bm25.get_scores(tokens), dtype="float32")
    if scores.size == 0:
        return []

    ranked_indices = np.argsort(scores)[::-1][:top_k]
    hits: list[dict] = []

    for index_id in ranked_indices:
        if index_id < 0 or index_id >= len(chunks):
            continue

        score = float(scores[index_id])
        chunk = dict(chunks[index_id])
        chunk.update(
            {
                "corpus": corpus,
                "_position": int(index_id),
                "index_firm_id": firm_id,
                "faiss_score": chunk.get("faiss_score"),
                "bm25_score": score,
                "combined_score": score,
                "retrieval_method": "bm25",
            }
        )
        hits.append(chunk)

    return hits


@lru_cache(maxsize=1)
def _public_provisions(index_root):
    return ProvisionLookup(_load_corpus_assets(index_root, "public", None)[1])


def _fuse(hits):
    """One reciprocal-rank vote per channel, using its best query variant."""
    merged = {}
    for channel, rows in hits:
        for rank, row in enumerate(rows, 1):
            if channel == "bm25" and row["bm25_score"] <= 0:
                continue
            candidate = merged.setdefault(row["chunk_id"], dict(row))
            if rank < candidate.get(channel + "_rank", float("inf")):
                candidate[channel + "_rank"] = rank
                candidate[channel + "_score"] = row[channel + "_score"]
    for candidate in merged.values():
        candidate["retrieval_method"] = "hybrid"
        candidate["combined_score"] = sum(
            11 / (10 + candidate[ch + "_rank"]) for ch in ("faiss", "bm25")
            if ch + "_rank" in candidate
        ) + 2 * candidate.get("provision_score", 0)
    # Equal heading scores can arrive in hash-dependent term order. Break
    # ties by stable corpus position before applying the inference budget.
    return sorted(merged.values(), key=lambda row: (-row["combined_score"], row["_position"]))


def _search_corpus(query_variants, corpus, index_root, firm_id=None):
    index, chunks, bm25 = _load_corpus_assets(index_root, corpus, firm_id)
    hits = []
    for query in query_variants:
        hits.append(("faiss", _faiss_hits(query, index, chunks, corpus, firm_id)))
        hits.append(("bm25", _bm25_hits(query, bm25, chunks, corpus, firm_id)))
    if corpus == "public":
        provisions = _public_provisions(index_root).search(query_variants[0], chunks)
        hits.append(("provision", [
            dict(chunks[i], corpus=corpus, index_firm_id=None, provision_score=score, _position=i)
            for i, score in provisions.items()
        ]))
    rows = _fuse(hits)
    requested = citations(query_variants[0])
    if corpus == "public" and requested:
        titles = _public_provisions(index_root).matching_titles(query_variants[0])
        rows = [r for r in rows if requested & citations(r.get("section_hint") or "")
                and (not titles or r.get("law_title") in titles)]
    return rows


def _search_corpus_bm25_only(query_variants: list[str], corpus: str, index_root: str, firm_id: str | None = None) -> list[dict]:
    _, chunks, bm25 = _load_corpus_assets(index_root, corpus, firm_id)
    collected: list[dict] = []

    for query in query_variants:
        collected.extend(_bm25_hits(query, bm25, chunks, corpus, firm_id))

    return _dedupe_by_chunk_id(collected)


def _access_level_allows(role: str, access_level: str) -> bool:
    role = role.lower()
    access_level = access_level.lower()

    if role == "public":
        return access_level == "public"
    if role == "user":
        return access_level in {"firm", "user", "public"}
    if role == "admin":
        return access_level in {"firm", "user", "admin", "public"}
    return False


def _apply_access_filter(candidates: list[dict], role: str, firm_id: str | None) -> list[dict]:
    filtered: list[dict] = []
    role_lower = role.lower()

    for candidate in candidates:
        candidate_access = str(candidate.get("access_level", "public")).lower()
        candidate_firm_id = candidate.get("firm_id")

        if candidate.get("corpus") == "firm":
            if role_lower == "public" or not firm_id or candidate_firm_id != firm_id:
                continue

        elif candidate_firm_id or candidate_access != "public":
            continue

        if not _access_level_allows(role_lower, candidate_access):
            continue

        filtered.append(candidate)

    return filtered


def _rerank_candidates(query, candidates, top_k=RERANK_TOP_K):
    if not candidates:
        return []
    pairs = [(query, c["text"]) for c in candidates]
    scores = get_reranker_backend().predict(pairs)
    rows = [dict(c, rerank_score=float(score)) for c, score in zip(candidates, scores)]
    return sorted(rows, key=lambda c: -c["rerank_score"])[:top_k]


def _filter_by_relevance(ranked):
    """Use absolute model scores. The relevance scale is not a probability."""
    accepted = []
    for row in ranked:
        raw = row["rerank_score"]
        if not math.isfinite(raw) or raw < MIN_LOGIT:
            continue
        strength = row.get("provision_score", 0)
        score = raw + 3 * strength + 0.5 * row["combined_score"]
        accepted.append(dict(row, combined_score=score, close_match=False,
                             relevance_score=1 / (1 + math.exp(-score / 4)),
                             low_confidence=raw < MIN_ANSWER_LOGIT))
    accepted.sort(key=lambda r: -r["combined_score"])
    # Keep the decision stable when the caller requests just one result.
    if len(accepted) > 1:
        first, second = accepted[:2]
        first["close_match"] = first["combined_score"] - second["combined_score"] < 1.0
    return accepted


def confidence_for(rows):
    if not rows or rows[0].get("low_confidence"):
        return "low"
    best = rows[0]
    agreement = best.get("provision_score", 0) >= 0.5 or (
        best.get("faiss_rank", 100) <= 10 and best.get("bm25_rank", 100) <= 10)
    return "high" if agreement and not best.get("close_match") and best["rerank_score"] >= 4 else "medium"


def _with_context(rows, index_root, top_k):
    """Include consecutive overlapping windows from the strongest public provision."""
    if not rows or top_k == 1:
        return rows[:top_k]
    lead = rows[0]
    hint = lead.get("section_hint") or ""
    if (lead["corpus"] != "public" or lead["low_confidence"]
            or not hint.startswith(("Section ", "Article "))):
        return rows[:top_k]
    chunks = _load_corpus_assets(index_root, "public", None)[1]
    start = lead["_position"]
    result = [lead]
    for nxt in chunks[start + 1:start + min(4, top_k)]:
        if (nxt.get("firm_id") or nxt.get("access_level") != "public"
                or any(nxt.get(k) != lead.get(k) for k in ("source_doc", "law_title", "section_hint"))
                or body(nxt)[:80] not in body(result[-1])[-240:]):
            break
        result.append(dict(nxt, corpus="public", retrieval_method="continuation",
                           note="Continuation of the top provision"))
    seen = {r["chunk_id"] for r in result}
    result.extend(r for r in rows[1:] if r["chunk_id"] not in seen)
    return result[:top_k]


def get_accessible_corpora(role: str, firm_id: str | None = None) -> list[str]:
    """
    Return the corpora a user role may search.

    Args:
        role: User role string.
        firm_id: Optional firm identifier used to unlock firm index access.

    Returns:
        Ordered list of corpora to search.
    """

    role_lower = role.lower()
    if role_lower == "public":
        return ["public"]
    if role_lower in {"user", "admin"}:
        return ["public", "firm"] if firm_id else ["public"]
    return ["public"]


def _resolve_corpora(
    role: str,
    firm_id: str | None,
    corpora: list[str] | tuple[str, ...] | None,
) -> list[str]:
    accessible_corpora = get_accessible_corpora(role, firm_id)
    if corpora is None:
        return accessible_corpora

    resolved: list[str] = []
    for corpus in corpora:
        normalized = str(corpus).strip().lower()
        if normalized not in {"public", "firm"}:
            raise ValueError(f"Unsupported corpus: {corpus}")
        if normalized not in accessible_corpora:
            raise ValueError(f"{normalized} corpus is not accessible for this user")
        if normalized not in resolved:
            resolved.append(normalized)

    if not resolved:
        raise ValueError("At least one corpus must be selected")
    return resolved


def retrieve_chunks(
    query: str,
    role: str = "public",
    firm_id: str | None = None,
    index_root: str = DEFAULT_INDEX_ROOT,
    expand: bool = True,
    top_k: int = RERANK_TOP_K,
    corpora: list[str] | tuple[str, ...] | None = None,
) -> list[dict]:
    """
    Run the full hybrid retrieval pipeline for a query.

    Args:
        query: User query string.
        role: Access role for filtering.
        firm_id: Firm identifier for firm-scoped retrieval.
        index_root: Root directory containing index folders.
        expand: Whether to run query expansion before searching.
        top_k: Number of reranked results to return.
        corpora: Optional explicit corpus selection, such as ["firm"] for firm-only search.

    Returns:
        Ranked chunk dictionaries with retrieval metadata.
    """

    cleaned_query = query.strip()
    if top_k <= 0 or not _normalize_query_text(cleaned_query):
        return []

    accessible_corpora = _resolve_corpora(role, firm_id, corpora)
    query_variants = _build_query_variants(cleaned_query, expand=expand and "firm" not in accessible_corpora)
    if not query_variants:
        query_variants = [cleaned_query]

    all_candidates: list[dict] = []

    for corpus in accessible_corpora:
        corpus_firm_id = firm_id if corpus == "firm" else None
        try:
            all_candidates.extend(_search_corpus(query_variants, corpus, index_root, corpus_firm_id))
        except EmptyVault:
            continue

    allowed = _apply_access_filter(all_candidates, role, firm_id)
    shortlist = _dedupe_by_chunk_id(allowed)[:RERANK_BUDGET]
    ranked = _rerank_candidates(cleaned_query, shortlist, top_k=len(shortlist))
    relevant = _filter_by_relevance(ranked)
    return _with_context(relevant, index_root, top_k)


def retrieve_bm25_only(
    query: str,
    role: str = "public",
    firm_id: str | None = None,
    index_root: str = DEFAULT_INDEX_ROOT,
    expand: bool = True,
    top_k: int = RERANK_TOP_K,
    corpora: list[str] | tuple[str, ...] | None = None,
) -> list[dict]:
    """
    Run the BM25-only baseline without FAISS or reranking.

    Args:
        query: User query string.
        role: Access role for filtering.
        firm_id: Firm identifier for firm-scoped retrieval.
        index_root: Root directory containing index folders.
        expand: Whether to run query expansion before searching.
        top_k: Number of results to return.
        corpora: Optional explicit corpus selection, such as ["firm"] for firm-only search.

    Returns:
        BM25-ranked chunk dictionaries with retrieval metadata.
    """

    cleaned_query = query.strip()
    if not cleaned_query:
        return []

    accessible_corpora = _resolve_corpora(role, firm_id, corpora)
    query_variants = _build_query_variants(cleaned_query, expand=expand and "firm" not in accessible_corpora)
    if not query_variants:
        query_variants = [cleaned_query]

    all_candidates: list[dict] = []

    for corpus in accessible_corpora:
        corpus_firm_id = firm_id if corpus == "firm" else None
        try:
            all_candidates.extend(_search_corpus_bm25_only(query_variants, corpus, index_root, corpus_firm_id))
        except EmptyVault:
            continue

    merged_candidates = _dedupe_by_chunk_id(all_candidates)
    filtered_candidates = _apply_access_filter(merged_candidates, role, firm_id)
    return filtered_candidates[:top_k]



