"""Offline extraction checks on disposable PDFs. Never opens a firm vault."""
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

import fitz

from core.ingest_private import InvalidPDF, _extract
from core.ingestion.pipeline import pdf_chunks


def image_page(doc, source):
    page = doc.new_page(width=source.rect.width, height=source.rect.height)
    page.insert_image(page.rect, pixmap=source.get_pixmap(dpi=180, colorspace=fitz.csGRAY))
    return page


def fixture(path, kind):
    with fitz.open() as doc, fitz.open() as source:
        if kind == "mixed":
            doc.new_page().insert_text((48, 48), "Section 10. Original native clause.")
            doc.new_page()
        page = source.new_page()
        if kind == "urdu":
            page.insert_htmlbox((48, 80, 530, 300),
                                '<div dir="rtl" style="font-size:24pt">عدالت میں درخواست جمع کرائیں</div>')
        elif kind != "blank":
            page.insert_text((48, 115), "Section 12. Record keeping\nThe registrar must retain each notice for 30 days.",
                             fontsize=17)
        scan = image_page(doc, page)
        if kind == "footer":
            scan.insert_text((200, 790), "Page 1 of 1")
        doc.save(path, deflate=True)


def tokens(text):
    return set(re.findall(r"\w+", text.casefold()))


def run():
    results = {}
    with TemporaryDirectory() as folder:
        path = Path(folder) / "sample.pdf"
        for kind in ("scan", "mixed", "footer", "blank", "urdu"):
            fixture(path, kind)
            for scope in ("public", "admin"):
                try:
                    rows = pdf_chunks(path) if scope == "public" else _extract(path, "audit", "admin")
                except InvalidPDF:
                    rows = []
                text = " ".join(c["text"] for c in rows)
                results[kind + "_" + scope] = {
                    "rows": len(rows), "pages": [[r["page_start"], r["page_end"]] for r in rows],
                    "native": "Original native clause." in text,
                    "scan": "retain each notice for 30 days" in text,
                    "urdu_words": sorted(tokens(text) & tokens("عدالت میں درخواست جمع کرائیں")),
                    "ocr_pages": sorted({n for r in rows for n in r.get("ocr_pages", [])}),
                    "scope_ok": all(c["access_level"] == scope and
                                    c["firm_id"] == ("audit" if scope == "admin" else None) for c in rows),
                }
        for filename in ("pakistan_contract_act_1872.pdf", "pakistan_penal_code.pdf",
                         "constitution_of_pakistan.pdf"):
            with fitz.open(Path("data/public") / filename) as src:
                page = next(p for p in src if len(p.get_text()) > 1200 and
                            "contents" not in p.get_text().lower() and "....." not in p.get_text())
                for sample in (page, src[len(src) // 2]):
                    with fitz.open() as scan:
                        expected = tokens(sample.get_text())
                        image_page(scan, sample)
                        scan.save(path, deflate=True)
                        actual = tokens(" ".join(c["text"] for c in pdf_chunks(path)))
                        results[f"{filename} p.{sample.number + 1}"] = {
                            "unique_tokens": len(expected), "recovered": len(actual & expected)}
    return results


def private_search():
    from core.ingest_private import ingest_firm_pdf
    from core.retriever import retrieve_chunks

    with TemporaryDirectory() as folder:
        path = Path(folder) / "sample.pdf"
        fixture(path, "mixed")
        ingest_firm_pdf(path, "audit", "admin", index_root=folder)

        def search(role, firm):
            return retrieve_chunks("How long must the registrar retain each notice?", role, firm,
                                   folder, expand=False, corpora=["firm"])

        hits = search("admin", "audit")
        return {"top_page": hits[0]["page_start"] if hits else None,
                "ocr_pages": hits[0].get("ocr_pages", []) if hits else [],
                "contains_duration": bool(hits and "30 days" in hits[0]["text"]),
                "member_hits": len(search("user", "audit")),
                "other_firm_hits": len(search("admin", "other"))}


if __name__ == "__main__":
    result = private_search() if "--search" in sys.argv else run()
    Path(sys.argv[1]).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
