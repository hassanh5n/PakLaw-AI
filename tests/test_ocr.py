"""OCR regressions with synthetic PDFs and isolated temporary storage."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fitz

from core import generator
from core.ingest_private import InvalidPDF, _extract
from core.ingestion import extractor
from core.ingestion.pipeline import document_chunks, pdf_chunks
from tests.test_generation import passage
from tools.ocr_audit import fixture


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "test.pdf"

    def test_native_text_does_not_require_ocr(self):
        with fitz.open() as doc:
            doc.new_page().insert_text((70, 70), "Section 7. Repealed.")
            doc.new_page()
            doc.save(self.path)
        with patch.object(extractor, "_recognize") as recognize:
            row, = pdf_chunks(self.path)
            recognize.assert_not_called()
        self.assertNotIn("ocr_pages", row)
        self.assertEqual(row["section_hint"], "Section 7")

    def test_scanned_continuation_marks_only_affected_chunks(self):
        rows = document_chunks([(1, "Section 5. First line"), (3, "continued on the scan."),
                                (4, "Section 6. Last line.")], "case.pdf", ocr_pages={3})
        self.assertEqual(rows[0]["ocr_pages"], [3])
        self.assertEqual((rows[0]["page_start"], rows[0]["page_end"]), (1, 3))
        self.assertNotIn("ocr_pages", rows[1])

    def test_missing_models_reject_mixed_upload(self):
        fixture(self.path, "mixed")
        with patch.object(extractor, "MODELS", self.path.parent), \
             self.assertRaisesRegex(InvalidPDF, "OCR models unavailable"):
            _extract(self.path, "north", "admin")

    def test_scan_limits_apply_before_rendering(self):
        fixture(self.path, "scan")
        for limit in ("MAX_OCR_PAGES", "MAX_SOURCE_PIXELS", "MAX_PIXELS"):
            with self.subTest(limit=limit), patch.object(extractor, limit, 0), \
                 patch.object(fitz.Page, "get_pixmap") as render, self.assertRaises(InvalidPDF):
                _extract(self.path, "north", "firm")
            render.assert_not_called()

    def test_timeout_and_low_confidence_are_safe_failures(self):
        fixture(self.path, "mixed")
        for lang in ("eng", "urd"):
            (self.path.parent / f"{lang}.traineddata").touch()
        with patch.object(extractor, "MODELS", self.path.parent), \
             patch.object(extractor.subprocess, "run") as worker:
            worker.return_value.stdout = b'["private details", 44]'
            with self.assertRaisesRegex(InvalidPDF, "Uncertain OCR on PDF page 3"):
                _extract(self.path, "north", "firm")
            worker.side_effect = subprocess.TimeoutExpired("private details", 20)
            with self.assertRaises(InvalidPDF) as caught:
                _extract(self.path, "north", "firm")
            self.assertNotIn("private details", str(caught.exception))
            self.assertNotIn(str(self.path), str(worker.call_args.args))

    def test_ocr_is_searchable_but_cannot_back_an_automatic_answer(self):
        from backend.models.schemas import SourceChunk
        scan = passage(ocr_pages=[5])
        self.assertEqual(SourceChunk.from_retrieved(scan).ocr_pages, [5])
        with patch.object(generator, "_client") as client:
            for language in ("en", "ur", "ur-Latn"):
                result = generator.generate_result("What notice is required?", [passage(), scan],
                                                   api_key="test", language=language)
                self.assertEqual(result.status, "unverified")
                self.assertFalse(result.citations)
            client.assert_not_called()

    @unittest.skipUnless(all((extractor.MODELS / (lang + ".traineddata")).exists()
                             for lang in ("eng", "urd")), "run python -m tools.setup_ocr")
    def test_real_ocr_native_blank_scan_and_urdu(self):
        fixture(self.path, "mixed")
        first, last = pdf_chunks(self.path)
        self.assertNotIn("ocr_pages", first)
        self.assertIn("Original native clause.", first["text"])
        self.assertEqual(last["ocr_pages"], [3])
        self.assertEqual(last["section_hint"], "Section 12")
        self.assertIn("30 days", last["text"])
        fixture(self.path, "urdu")
        row, = _extract(self.path, "north", "admin")
        self.assertIn("عدالت", row["text"])
        self.assertEqual((row["firm_id"], row["access_level"]), ("north", "admin"))
        fixture(self.path, "blank")
        self.assertFalse(pdf_chunks(self.path))
