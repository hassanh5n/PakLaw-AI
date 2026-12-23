# Step 4 production retrieval comparison

Hybrid search returned a labeled passage first for 20 of 30 questions, up from 10. It found 44 of the 56 reviewed evidence spans within eight results, up from 26. All labeled spans were returned for 24 questions, up from 14.

| Search | Step | Hit@1 | Hit@8 | Spans@8 | Precision@8 | Recall@8 | MRR@8 | nDCG@8 | Median ms | p95 ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Hybrid | 3 | 10/30 | 23/30 | 26/56 | 10.0% | 58.5% | 0.471 | 0.438 | 2646 | 5212 |
| Hybrid | 4 | 20/30 | 27/30 | 44/56 | 11.7% | 83.6% | 0.756 | 0.738 | 3766 | 5107 |
| FAISS | 3 | 11/30 | 19/30 | 24/56 | 8.8% | 50.1% | 0.455 | 0.397 | 60 | 86 |
| FAISS | 4 | 10/30 | 24/30 | 37/56 | 10.0% | 75.3% | 0.476 | 0.540 | 58 | 76 |
| BM25 | 3 | 8/30 | 13/30 | 15/56 | 5.4% | 35.5% | 0.331 | 0.313 | 248 | 299 |
| BM25 | 4 | 12/30 | 21/30 | 35/56 | 9.2% | 65.8% | 0.504 | 0.530 | 170 | 227 |

## Gains and regressions

- Hybrid search gained five top-eight hits covering valid agreements, life and liberty, cheating, tax return filing and tax residency. Company formation dropped out. The private company and theft definitions remained misses.
- Hybrid median latency rose 42% on CPU. The reranker now reads longer passages. The measured p95 fell slightly. FAISS alone lost one first-place hit overall.
- All three off-topic queries still returned results. The number of unflagged results increased from 12 to 14 across these controls. No relevance thresholds were changed.
- The public index shrank from 20,637 to 13,044 passages and from 47.7 MB to 38.0 MB. Individual firms' existing indexes were left untouched.

## How the comparison was made

Both runs used the same eight public PDFs, 30 English public queries covering seven PDFs, 56 reviewed evidence spans and three off-topic controls. The evaluator and retrieval code have identical SHA-256 hashes in both JSON reports. Both runs used the same CPU, model versions and number of threads, with top k set to eight. Query expansion and answer generation were off. These are retrieval results only.

A question counts as a hit when at least one top-eight passage contains a labeled span in the expected PDF. Span coverage counts each of the 56 spans once per question if it appears in any returned passage of that PDF, excluding search headings. This uses the returned IDs in each report and the corresponding saved passage files. Grouping evidence into longer passages changed the number of relevant question-passage pairs from 54 to 39. That changes the denominator for passage recall and the number of possible precision hits. Compare query hits, rank, and span coverage alongside precision. Latencies are single-run observations on this computer.

## Index checks

- Re-extracted the public corpus and matched all 13,044 passage bodies to cleaned text on the indicated physical PDF pages. Of these, 2,093 span multiple pages.
- Verified 12,716 location hints, consisting of 8,534 section labels, 757 article labels and 3,425 schedule or annex labels. The earlier index had 31 hints and no page ranges. Coverage measures the presence of labels. Only a sample was reviewed for correctness.
- Confirmed 43 law titles across eight PDFs, including 36 individual laws in the labour compilation. All 56 evidence spans resolve without the added search headings.
- Checked passage IDs, FAISS dimensions and normalization, BM25 token counts and ordering, and identical passage generation on Python 3.11 and 3.13. The final build reused Step 4 vectors only for exactly unchanged embedding inputs and re-embedded the remaining 3,493 passages.
- The extractor reads text layers. Image-only pages need OCR. Printed folios and PDF page numbers can differ. Section detection is heuristic, particularly in amended provisions and tables.

## Reproduction

Use the project root, Git LFS assets and the project virtual environment. The public ingestion command rebuilds the three public index files, so save a copy first if you need to retain local changes.

```powershell
python -m unittest discover
python -m core.ingest_public
python -m tests.verify_public_index
python evaluation.py --no-generate --top-k 8 --json-out reports/recheck.json
npm.cmd --prefix frontend run build
```

See the [Step 3 results](step3-production.json) and [Step 4 results](step4-production.json) for per-query ranks, controls, package versions and file hashes. GitHub commit `23b7f5d` preserves the earlier production index.
