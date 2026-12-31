"""Shared public and firm ingestion. No ranking or model dependencies."""

import re
from pathlib import Path

from .chunker import chunk_pages
from .cleaner import clean_page
from .extractor import extract_text_from_pdf
from .tagger import PUBLIC_TITLES, tag_chunks

_ENACTMENT = re.compile(r"\bwhere\s*as\b|it is hereby enacted|^an (?:act|ordinance) to\b", re.I | re.M)
_CONTENTS = re.compile(r"^[ \t]*(?:TABLE OF )?CONTENTS\b", re.M | re.I)
_ACT_TITLE = re.compile(r"^(?:THE )?([A-Z][A-Z’'() ,\n-]+?(?:ACT|ORDINANCE),\s*\d{4})", re.M)


def _statutes(pages, source):
    # The labour anthology restarts pagination for each independent Act.
    starts = [0]
    if source == "labour_laws.pdf":
        starts.extend(i for i, (_, text) in enumerate(pages) if i and
                      (re.match(r"\s*Page 1 of ", text) or _CONTENTS.search(text[:300])))
    for a, b in zip(starts, starts[1:] + [len(pages)]):
        part = [(n, clean_page(text, source)) for n, text in pages[a:b]]
        part = [(n, text) for n, text in part if text]
        if not part:
            continue
        title = None
        if source == "labour_laws.pdf":
            match = _ACT_TITLE.search(part[0][1][:220])
            if match:
                title = " ".join(match[1].split()).title().replace("’S", "’s").replace("'S", "'s")
        # Some editions don't label the contents. Never discard pages of an
        # arbitrary upload just because it contains the word "whereas".
        known_toc = source in {
            "code_of_criminal_procedure_1898.pdf", "constitution_of_pakistan.pdf",
            "income_tax_ordinance_2001.pdf", "pakistan_company_act_2017.pdf", "labour_laws.pdf",
        }
        if source and (known_toc or _CONTENTS.search(part[0][1][:500])):
            for i, (number, text) in enumerate(part[:50]):
                if _ENACTMENT.search(text):
                    part = part[i:]
                    if source == "code_of_criminal_procedure_1898.pdf":
                        start = text.find("CODE OF CRIMINAL PROCEDURE\n")
                        if start >= 0:
                            part[0] = (number, text[start:])
                    if source == "labour_laws.pdf" and text.startswith("THE SCHEDULE\n"):
                        part[0] = (number, text.split("\n", 1)[1])
                    break
        yield title, part


def document_chunks(pages, source_doc, firm_id=None, access_level="public", *, ocr_pages=()):
    chunks = []
    edition = source_doc.lower() if firm_id is None and access_level == "public" else ""
    for title, part in _statutes(pages, edition):
        if not any(c.isalpha() for _, text in part for c in text):
            continue
        passages = chunk_pages(part, constitution="constitution" in edition,
                               numbered_only=edition in PUBLIC_TITLES, ocr_pages=ocr_pages)
        chunks.extend(tag_chunks(passages, source_doc, firm_id, access_level, title))
    return chunks


def pdf_chunks(pdf_path, firm_id=None, access_level="public"):
    ocr_pages = set()
    pages = extract_text_from_pdf(pdf_path, ocr_pages=ocr_pages)
    return document_chunks(pages, Path(pdf_path).name, firm_id, access_level, ocr_pages=ocr_pages)
