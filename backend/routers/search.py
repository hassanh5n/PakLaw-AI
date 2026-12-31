from __future__ import annotations

from functools import partial

from anyio import to_thread
from fastapi import APIRouter, Depends

from backend.auth import get_current_user, require_roles
from backend.config import INDEX_ROOT
from backend.models.schemas import SearchRequest, SearchResponse, SourceChunk

from core.access_control import UserRecord

router = APIRouter(prefix="/search", tags=["search"])


async def _run_search(
    *,
    mode: str,
    payload: SearchRequest,
    role: str,
    firm_id: str | None,
    corpora: list[str],
) -> SearchResponse:
    from core.generator import generate_result
    from core.languages import detect, message
    from core.retriever import confidence_for, retrieve_chunks

    retriever_call = partial(
        retrieve_chunks,
        payload.query,
        role=role,
        firm_id=firm_id,
        index_root=str(INDEX_ROOT),
        expand=payload.expand and mode == "public",
        top_k=payload.top_k,
        corpora=corpora,
    )
    chunks = await to_thread.run_sync(retriever_call)
    language = detect(payload.query) if payload.answer_language == "auto" else payload.answer_language

    answer = None
    status = "disabled"
    citations = []
    qualifications = []
    scope_note = None
    if payload.include_answer and mode != "public":
        status = "local_only"
        answer = ("Private search returns local source passages only." if chunks
                  else "No relevant evidence found in the selected documents.")
        if language != "en":
            answer = message("local_only" if chunks else "no_evidence", language)
    elif payload.include_answer:
        result = await to_thread.run_sync(partial(generate_result, payload.query, chunks, language=language))
        answer, status, citations = result.answer, result.status, list(result.citations)
        qualifications = list(result.qualification_sources)
        scope_note = result.scope_note

    return SearchResponse(
        mode=mode,
        query=payload.query,
        answer_language=language,
        answer=answer,
        answer_status=status,
        citations=citations,
        qualification_sources=qualifications,
        scope_note=scope_note,
        confidence=confidence_for(chunks),
        sources=[SourceChunk.from_retrieved(chunk) for chunk in chunks],
    )


@router.post("/public", response_model=SearchResponse)
async def public_search(payload: SearchRequest) -> SearchResponse:
    return await _run_search(
        mode="public",
        payload=payload,
        role="public",
        firm_id=None,
        corpora=["public"],
    )


@router.post("/firm", response_model=SearchResponse)
async def firm_search(
    payload: SearchRequest,
    user: UserRecord = Depends(require_roles("user", "admin")),
) -> SearchResponse:
    return await _run_search(
        mode="firm",
        payload=payload,
        role=user.role,
        firm_id=user.firm_id,
        corpora=["firm"],
    )


@router.post("/combined", response_model=SearchResponse)
async def combined_search(
    payload: SearchRequest,
    user: UserRecord = Depends(get_current_user),
) -> SearchResponse:
    corpora = ["public", "firm"] if user.firm_id and user.role in {"user", "admin"} else ["public"]
    return await _run_search(
        mode="combined",
        payload=payload,
        role=user.role,
        firm_id=user.firm_id,
        corpora=corpora,
    )
