"""Build a complete firm revision privately, then publish under a per-firm lock."""
from contextlib import ExitStack
import os
from pathlib import Path
import pickle
import shutil
from tempfile import TemporaryDirectory
from threading import Lock
from uuid import uuid4

import faiss
import fitz

from core.build_bm25 import build_bm25_index
from core.firm_paths import VaultUnavailable, firm_directory, locked_vault, pdf_name
from core.ingestion.index_builder import build_faiss_index
from core.ingestion.extractor import OCRError, extract_pages
from core.ingestion.pipeline import document_chunks

MAX_PDF_BYTES = 25 * 1024 * 1024
MAX_PAGES = 1000
_pdf_lock = Lock()


class InvalidPDF(ValueError):
    pass


def _extract(path, firm_id, access):
    if not 0 < path.stat().st_size <= MAX_PDF_BYTES:
        raise InvalidPDF("Select a nonempty PDF up to 25 MiB.")
    with path.open("rb") as stream:
        if not stream.read(5) == b"%PDF-":
            raise InvalidPDF("Only PDF uploads are supported.")
    try:
        # MuPDF document operations must not run concurrently in one process.
        with _pdf_lock, fitz.open(path) as doc:
            if not doc.is_pdf or doc.needs_pass or not 1 <= len(doc) <= MAX_PAGES:
                raise InvalidPDF("Provide an unencrypted PDF with 1 to 1,000 pages.")
            ocr_pages = set()
            pages = extract_pages(doc, ocr_pages)
    except OCRError as exc:
        raise InvalidPDF(str(exc)) from exc
    except InvalidPDF:
        raise
    except (RuntimeError, ValueError, fitz.FileDataError) as exc:
        raise InvalidPDF("Unable to read this PDF.") from exc
    chunks = document_chunks(pages, path.name, firm_id, access, ocr_pages=ocr_pages)
    if not chunks:
        raise InvalidPDF("No usable text found. Please provide a clearer scan or a searchable PDF.")
    return chunks


def _validate_files(directory, stem, firm_id):
    with (directory / f"{stem}_chunks.pkl").open("rb") as stream:
        rows = pickle.load(stream)
    with (directory / f"{stem}_bm25.pkl").open("rb") as stream:
        bm25 = pickle.load(stream)
    index = faiss.read_index(str(directory / f"{stem}.faiss"))
    if not rows or not index.ntotal == len(rows) == bm25.corpus_size:
        raise VaultUnavailable("Inconsistent private index.")
    if any(r.get("firm_id") != firm_id or r.get("access_level") not in {"firm", "admin", "user"}
           for r in rows):
        raise VaultUnavailable("Invalid private document scope.")
    return rows


def _publish(folder, revision, moves):
    # A persistent marker prevents serving a mixed revision after a process crash.
    marker = folder / ".publishing"
    marker.write_text(revision, encoding="ascii")
    changed = []
    try:
        for source, target, backup in moves:
            os.replace(source, target)
            changed.append((target, backup))
    except BaseException:
        for target, backup in reversed(changed):
            if backup.exists():
                shutil.copy2(backup, target)
            else:
                target.unlink(missing_ok=True)
        marker.unlink()
        raise
    marker.unlink()


def ingest_firm_pdfs_batch(pdf_paths, firm_id, access_level="firm", *, index_root="indexes", data_root=None):
    if access_level not in {"firm", "admin"} or not pdf_paths:
        raise ValueError("Select private documents and a valid access level.")
    paths = [Path(p) for p in pdf_paths]
    names = {pdf_name(p.name).casefold() for p in paths}
    if len(names) != len(paths):
        raise ValueError("Duplicate PDF name in upload batch.")

    with locked_vault(index_root, firm_id) as folder, ExitStack() as stack:
        stem = f"firm_{firm_id}"
        files = [stem + suffix for suffix in (".faiss", "_chunks.pkl", "_bm25.pkl")]
        existing = []
        if any((folder / name).exists() for name in files):
            if not all((folder / name).is_file() for name in files):
                raise VaultUnavailable("Incomplete firm index.")
            existing = _validate_files(folder, stem, firm_id)
        # Replacing a source must never silently downgrade its access.
        for row in existing:
            if row["source_doc"].casefold() in names and (
                row["access_level"] != access_level or row["source_doc"] not in {p.name for p in paths}
            ):
                raise ValueError("The existing filename or access level conflicts with this upload.")
        rows = [row for row in existing if row["source_doc"].casefold() not in names]
        del existing
        for path in paths:
            rows.extend(_extract(path, firm_id, access_level))

        revision = uuid4().hex
        stage = Path(stack.enter_context(TemporaryDirectory(dir=folder, prefix="stage-")))
        moves = []
        if data_root is not None:
            data = firm_directory(data_root, firm_id)
            data.mkdir(parents=True, exist_ok=True)
            incoming = Path(stack.enter_context(TemporaryDirectory(dir=data, prefix="stage-")))
            for path in paths:
                shutil.copyfile(path, incoming / path.name)
                moves.append((incoming / path.name, data / path.name, data / ".backups" / revision / path.name))
        for name in [*files, ".revision"]:
            moves.append((stage / name, folder / name, folder / ".backups" / revision / name))

        for _, target, backup in moves:
            if target.is_symlink():
                raise VaultUnavailable("Unexpected link in firm storage.")
            if target.exists():
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup)

        build_faiss_index(rows, str(stage), stem)
        del rows
        build_bm25_index(str(stage / files[1]), str(stage), stem)
        _validate_files(stage, stem, firm_id)
        (stage / ".revision").write_text(revision, encoding="ascii")
        _publish(folder, revision, moves)


def ingest_firm_pdf(pdf_path, firm_id, access_level="firm", **kwargs):
    ingest_firm_pdfs_batch([pdf_path], firm_id, access_level, **kwargs)


def store_uploads(uploads, firm_id, access_level, data_root, index_root):
    """Keep incoming bytes away from published source files until validation succeeds."""
    with TemporaryDirectory() as tmp:
        paths = []
        for name, content in uploads:
            path = Path(tmp) / pdf_name(name)
            if len(content) > MAX_PDF_BYTES:
                raise InvalidPDF("PDF exceeds 25 MiB.")
            path.write_bytes(content)
            paths.append(path)
        ingest_firm_pdfs_batch(paths, firm_id, access_level, data_root=data_root, index_root=index_root)
