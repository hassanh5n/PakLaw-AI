"""Use the production prompt and citation format in the Streamlit client."""

from core.generator import (
    DEFAULT_GROQ_MODEL,
    MIN_RETRIEVED_CHUNKS_FOR_CONFIDENT_ANSWER,
    SYSTEM_PROMPT,
    _format_chunk,
    build_user_prompt,
    generate_answer,
    passage_text,
    source_reference,
)
