"""Prefer embedded text. Recognize image pages locally, preserving PDF numbering."""

import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

import fitz

from .cleaner import clean_text

MAX_OCR_PAGES = 40
MAX_PIXELS = 6_000_000
MAX_SOURCE_PIXELS = 40_000_000
MODELS = Path(__file__).resolve().parents[2] / ".tessdata"
WORKER = Path(__file__).with_name("ocr_worker.py").resolve()


class OCRError(ValueError):
    """Safe for upload responses."""


def _is_scan(page, text):
    if any(c.isalpha() for c in clean_text(text)):
        return False
    images = page.get_image_info()
    if not images:
        return False
    # Account for tiled scans and exclude small logos and signatures.
    rect = page.rect * page.derotation_matrix
    area = sum((fitz.Rect(im["bbox"]) & rect).get_area() for im in images)
    if area < 0.60 * rect.get_area():
        return False
    if sum(im["width"] * im["height"] for im in images) > MAX_SOURCE_PIXELS:
        raise OCRError("Scanned image exceeds the OCR size limit.")
    return True


def _recognize(page, timeout):
    width, height = (math.ceil(side * 200 / 72) for side in (page.rect.width, page.rect.height))
    if min(width, height) < 1 or max(width, height) > 6000 or width * height > MAX_PIXELS:
        raise OCRError("Scanned page exceeds the OCR size limit.")
    if not all((MODELS / f"{lang}.traineddata").is_file() for lang in ("eng", "urd")):
        raise OCRError("OCR models unavailable. Ask the operator to run python -m tools.setup_ocr.")
    pix = page.get_pixmap(dpi=200, colorspace=fitz.csGRAY, alpha=False, annots=False)
    env = {key: os.environ[key] for key in ("SystemRoot", "PATH", "TEMP", "TMP") if key in os.environ}
    env.update(OMP_THREAD_LIMIT="1", OPENBLAS_NUM_THREADS="1")
    try:
        # Never put a document path or extracted text on the command line.
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(WORKER), str(pix.width), str(pix.height), str(MODELS)],
            input=pix.samples, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=timeout, check=True, env=env,
        )
        text, score = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise OCRError("Local OCR failed or timed out. Please check the scan and OCR setup.") from exc
    if not text and not score:
        return ""
    if score < 65 or sum(c.isalpha() for c in text) < 5:
        raise OCRError(f"Uncertain OCR on PDF page {page.number + 1}. Please supply a clearer scan.")
    return text


def extract_pages(doc, ocr_pages):
    pages = []
    deadline = None
    attempts = 0
    for number, page in enumerate(doc, 1):
        text = page.get_text()
        if _is_scan(page, text):
            attempts += 1
            if attempts > MAX_OCR_PAGES:
                raise OCRError(f"Split the PDF into files with at most {MAX_OCR_PAGES} scanned pages.")
            if deadline is None:
                deadline = time.monotonic() + 120
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise OCRError("OCR time limit exceeded. Please split the PDF.")
            text = _recognize(page, min(20, remaining))
            if text:
                ocr_pages.add(number)
        if text.strip():
            pages.append((number, text))
    return pages


def extract_text_from_pdf(pdf_path: str, *, ocr_pages=None) -> list[tuple[int, str]]:
    with fitz.open(pdf_path) as doc:
        if not doc.is_pdf or doc.needs_pass:
            raise ValueError("Provide an unencrypted PDF.")
        return extract_pages(doc, set() if ocr_pages is None else ocr_pages)


def is_text_extractable(pdf_path: str) -> bool:
    """Compatibility probe. Ingestion uses the extracted pages directly."""
    return any(any(c.isalpha() for c in text) for _, text in extract_text_from_pdf(pdf_path))
