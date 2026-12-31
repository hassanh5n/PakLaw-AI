"""Partition statutes before windowing. Offsets refer to the cleaned PDF text."""

import re
from bisect import bisect_right

MAX_CHARS = 720
OVERLAP = 170
# An amendment marker can precede the actual number, e.g. "2[25A.".
_HEADING = re.compile(
    r"^(?:\d{1,3}\[\s*|\[)?"
    r"(?:(?P<label>(?i:Article|Section|Art\.|Sec\.)) +(?P<explicit>\d{1,4}(?:-?[A-Z]{1,3})?)(?=[ .:—–-]|$)"
    r"|(?P<number>\d{1,3}(?:-?[A-Z]{1,3})?)\.(?=[^\d]|$))", re.M
)
_DIVISION = re.compile(r"^(?:CHAPTER|PART) [IVXLCDM\d-]+\b", re.M)
_SUPPLEMENT = re.compile(
    r"^(?:\d+\[|[\uf02a*])?(?:THE )?(?P<title>ANNEX\b|(?:[A-Z]+TH |FIRST |SECOND |THIRD )?SCHEDULE\b)"
    r"(?:[ –-]+(?P<roman>[IVXLCDM]+)\b)?", re.M
)


def _boundaries(text, constitution, numbered_only):
    marks = {0: None}
    for match in _DIVISION.finditer(text):
        marks[match.start()] = None
    for match in _HEADING.finditer(text):
        label = match["label"]
        # In the published editions headings are numeric. "Section 12 of"
        # at the start of a wrapped line is a cross-reference.
        if label and numbered_only:
            continue
        if not label:
            # "under Section\n32." and "pp. 771-\n773." continue a citation.
            before = text[max(0, match.start() - 40):match.start()].rstrip()
            if re.search(r"(?i)(?:\b(?:section|article)|\d+(?:-| and))$", before):
                continue
        article = label.lower().startswith("art") if label else constitution
        number = match["explicit"] or match["number"]
        marks[match.start()] = f"{'Article' if article else 'Section'} {number.upper()}"
    # Numbered items in a schedule are not sections of the main Act.
    supplements = {}
    for match in _SUPPLEMENT.finditer(text):
        title = match["title"].title()
        if match["roman"]:
            title += " " + match["roman"]
        supplements[match.start()] = title
        marks[match.start()] = None
    start = 0
    supplement = None
    for stop in sorted(marks)[1:] + [len(text)]:
        supplement = supplements.get(start, supplement)
        # The Constitution prints a numbered caption and then the enacted
        # article. The two numbers sometimes disagree. Use the operative one.
        if not supplement and constitution and marks[start] and marks.get(stop) and stop - start < 125:
            caption = text[start:stop].strip()
            if re.fullmatch(r"\d+[A-Z-]*\.\s*[^.;:()]+(?:etc\.)?", caption):
                # A superscript footnote can be fused to the printed number.
                if not marks[stop].split()[-1].endswith(marks[start].split()[-1]):
                    marks[start] = marks[stop]
                continue
        yield start, stop, supplement or marks[start]
        start = stop


def _windows(text, start, stop):
    while start < stop:
        end = min(start + MAX_CHARS, stop)
        if end < stop:
            # Prefer a completed sentence or clause, then a line or word.
            floor = start + MAX_CHARS * 2 // 3
            for sep in (".\n", ". ", ";\n", "\n", " "):
                pos = text.rfind(sep, floor, end)
                if pos >= 0:
                    end = pos + len(sep)
                    break
        yield start, end
        if end == stop:
            return
        # Round overlap up to a word boundary without risking a loop on
        # an unbroken string (e.g. a malformed table).
        start = end - OVERLAP
        boundary = max(text.rfind(s, start - 35, start) for s in (" ", "\n"))
        if boundary >= 0:
            start = boundary + 1


def chunk_pages(pages, constitution=False, numbered_only=False, *, ocr_pages=()):
    offsets, numbers, lines = [], [], []
    offset = 0
    for page, text in pages:
        offsets.append(offset)
        numbers.append(page)
        lines.append(text)
        offset += len(text) + 1
    text = "\n".join(lines)
    for start, stop, hint in _boundaries(text, constitution, numbered_only):
        for a, b in _windows(text, start, stop):
            body = text[a:b].strip()
            if not body or not any(c.isalnum() for c in body):
                continue
            a = text.index(body, a, b)
            first = bisect_right(offsets, a) - 1
            last = bisect_right(offsets, a + len(body) - 1) - 1
            scans = [n for n in numbers[first:last + 1] if n in ocr_pages]
            yield {
                "text": body,
                "section_hint": hint,
                "page_start": numbers[first],
                "page_end": numbers[last],
                **({"ocr_pages": scans} if scans else {}),
            }


def chunk_text(cleaned_text: str) -> list[str]:
    """Compatibility entry point for callers without page metadata."""
    return [piece["text"] for piece in chunk_pages([(1, cleaned_text)])]
