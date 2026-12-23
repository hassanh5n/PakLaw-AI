"""Read the PDF text layer once and keep physical, one-based page numbers."""

import fitz


def extract_text_from_pdf(pdf_path: str) -> list[tuple[int, str]]:
    pages = []
    with fitz.open(pdf_path) as doc:
        for number, page in enumerate(doc, 1):
            text = page.get_text()
            if text.strip():
                pages.append((number, text))
    return pages


def is_text_extractable(pdf_path: str) -> bool:
    """Compatibility probe. Ingestion uses the extracted pages directly."""
    return any(any(c.isalpha() for c in text) for _, text in extract_text_from_pdf(pdf_path))
