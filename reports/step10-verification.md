# Local OCR verification

The baseline is `eea9131` on `integration/reconcile-main`. The [measurements](step10-ocr.json) use temporary synthetic documents and rasterized local public pages. The audit ran before changing ingestion and again with the same fixtures afterward. No existing index was rebuilt, no live firm documents were used, and no deployment was performed.

## Extraction

The audit rasterizes two pages per public document at 180 dpi, puts each image in a new PDF with no text layer and runs the public chunking path. For each page, it compares the set of case-folded word tokens from its embedded text with the tokens recovered in the scanned copy's passages. Totals sum the individual page counts. Repeated words within a page count once. This measures token recall only. It cannot validate reading order, exact legal wording, false additions or translation accuracy.

| Source and physical PDF pages | Baseline | With OCR |
| --- | ---: | ---: |
| Contract Act, 2 and 33 | 0/315 | 309/315 |
| Penal Code, 1 and 83 | 0/254 | 254/254 |
| Constitution, 2 and 112 | 0/221 | 211/221 |
| Total | 0/790 | 774/790 (98.0%) |

Both public and administrator-only ingestion previously missed the image-only clause, the scan with a page footer and the Urdu example. They retained just the native passage in the mixed document. Both now recover the 30-day phrase in the English scans and all five distinct words in one typeset Urdu line. The mixed document retains native page 1, omits blank page 2 and marks only the scanned passage on page 3. A blank image yields no passage. These clean fixtures give limited evidence for real scans. Handwriting, skew, faint scans, stamps, tables, Nastaliq and extended Urdu documents need separate evaluation.

## Retrieval and access

- A temporary administrator-only index used the real local embedding, FAISS, BM25 and reranking pipeline. The duration question returned the scan on page 3 first, including the duration. An ordinary member of the same firm and an administrator from another firm received zero hits.
- The API regression test used a simulated recognizer and embeddings to inject a failed mixed-PDF replacement. The previous source and index revision survived. Tests also cover missing models, timeouts, low confidence, excessive dimensions and page counts, provenance across page boundaries and suppression of automatic answers.
- The public verifier reproduced all 13,044 passages, 12,716 section hints and 30 resolved questions. The index hashes were unchanged. All 90 English records matched after excluding retrieval duration. Hybrid search hit 30/30 at eight. The three off-topic controls remained empty. Both multilingual reports matched exactly with 30/30 at eight and 56/56 spans per script. The original labels, rankings and scoring rules were left intact.
- Python 3.13 passed 98 tests in the Streamlit environment and all 13 API tests in the separate backend process. Python 3.11 passed 107 tests and skipped four Streamlit tests. The frontend build passed with a stale Browserslist data warning.

## Operating limits

Native text takes priority. A page needs at least 60% image coverage and no alphabetic text after cleanup to qualify. This avoids small graphics and preserves existing searchable pages, but it can miss scans behind native headings or a corrupt text layer. Full-page rendering uses 200 dpi grayscale, a six-million-pixel output limit, a 6,000-pixel side limit and a 40-million-pixel source-image limit per candidate. Recognition runs on one page at a time in a separate process with a 20-second timeout, a 120-second budget checked before each recognition and a 40-scan limit per file. These limits do not provide a hard timeout for PDF parsing or rendering.

The local worker uses Tesseract with English and Urdu data. It rejects nonblank failures, confidence below 65 or fewer than five alphabetic characters. The threshold is a heuristic. It can reject short provisions and accept incorrect numbers. OCR passages remain searchable with a page warning, and automatic answers are withheld when the selected context contains OCR. Private and combined searches stay local. Neither OCR weights nor uploaded images are committed.

## Reproduction

Install the appropriate Python requirements and run `python -m tools.setup_ocr` once. Use a trusted local checkout with the public corpus, indexes and cached retrieval models. Run the following from the repository root with the Streamlit environment active. For the original baseline, use a separate checkout of `eea9131` with only the new audit script copied in, a different output directory and no OCR setup. The private search check requires the updated code.

```powershell
$env:HF_HUB_OFFLINE="1"
$env:TRANSFORMERS_OFFLINE="1"
$env:PYTHON_DOTENV_DISABLED="1"
$env:PYTHONUTF8="1"
$env:PYTHONHASHSEED="23"
$env:OMP_NUM_THREADS="2"
$env:MKL_NUM_THREADS="2"
New-Item -ItemType Directory -Force tmp/ocr-repeat | Out-Null
python -B -m tools.ocr_audit tmp/ocr-repeat/scan.json
python -B -m tools.ocr_audit tmp/ocr-repeat/search.json --search
python -B -m tests.verify_public_index
python -B evaluation.py --top-k 8 --no-generate --json-out tmp/ocr-repeat/en.json
python -B -m tools.language_audit tmp/ocr-repeat/languages.json
python -B -m unittest discover -v
npm.cmd --prefix frontend run build
```

Repeat unit discovery in the separate FastAPI environment with `httpx` installed. Keep model files under the ignored repository-level `.tessdata/` folder.
