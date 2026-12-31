from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class UserOut(BaseModel):
    username: str
    role: str
    firm_id: str | None = None
    corpora: list[str] = Field(default_factory=list)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class InviteRequest(BaseModel):
    model_config = {"extra": "forbid"}
    username: str = Field(min_length=3, max_length=80)


class SignupRequest(InviteRequest):
    password: str = Field(min_length=12, max_length=72)
    invite_code: str = Field(min_length=32, max_length=100)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1200)
    answer_language: Literal["auto", "en", "ur", "ur-Latn"] = "auto"
    top_k: int = Field(default=8, ge=1, le=12)
    expand: bool = True
    include_answer: bool = True


class SourceChunk(BaseModel):
    chunk_id: str | None = None
    source_doc: str | None = None
    law_title: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    ocr_pages: list[int] = Field(default_factory=list)
    section_hint: str | None = None
    law_domain: str | None = None
    access_level: str | None = None
    corpus: str | None = None
    firm_id: str | None = None
    text: str
    relevance_score: float | None = None
    rerank_score: float | None = None
    faiss_score: float | None = None
    bm25_score: float | None = None
    low_confidence: bool = False
    note: str | None = None

    @classmethod
    def from_retrieved(cls, chunk: dict) -> SourceChunk:
        """Return the quoted passage without its search-only heading."""
        source = cls(**chunk)
        if chunk.get("context"):
            source.text = source.text.removeprefix(chunk["context"] + "\n")
        return source


class AnswerCitation(BaseModel):
    source: int = Field(ge=1, description="One-based position in the unmodified sources array")
    text: str
    english_text: str | None = None
    quote: str


class SearchResponse(BaseModel):
    mode: str
    query: str
    answer_language: Literal["en", "ur", "ur-Latn"] = "en"
    answer: str | None = None
    answer_status: Literal["disabled", "local_only", "no_evidence", "weak_evidence",
                           "unsupported", "unverified", "unavailable", "partial", "supported"] = "disabled"
    citations: list[AnswerCitation] = Field(default_factory=list)
    qualification_sources: list[int] = Field(default_factory=list)
    scope_note: str | None = None
    confidence: str
    sources: list[SourceChunk]


class IngestResponse(BaseModel):
    ok: bool
    firm_id: str
    filename: str
    message: str

