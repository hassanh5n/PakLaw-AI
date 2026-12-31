# Step 5 retrieval comparison

The public hybrid pipeline now retrieves all 56 reviewed spans within eight results. This is coverage on 30 known English questions about seven PDFs. The corpus contains eight PDFs. No answer quality, new jurisdiction, or general legal accuracy claim follows from these figures.

| Hybrid | Step 4 | Step 5 |
|---|---:|---:|
| Hit@1 | 20/30 | 26/30 |
| Hit@8 | 27/30 | 30/30 |
| All labeled spans retrieved per question | 24/30 | 30/30 |
| Unique reviewed spans in top eight | 44/56 | 56/56 |
| Precision@8 | 11.67% | 16.25% |
| Mean passage recall@8 | 83.61% | 100% |
| MRR@8 | 0.756 | 0.918 |
| nDCG@8 | 0.738 | 0.937 |
| Median ms | 3,766 | 1,014 |
| P95 ms | 5,107 | 1,211 |
| Off-topic controls returning no sources | 0/3 | 3/3 |

The [Step 4](step4-production.json) and [Step 5](step5-production.json) runs use the same evaluator, questions, source files, labels, top eight, CPU, two Torch threads, package versions and public indexes. Expansion and generation were off. The evaluator and all three index SHA-256 hashes match. The new provision helper is in `core/provisions.py` (Windows worktree SHA-256 `cd5c8508710cfcc1b510685db0b8fd56528e822ad447b816c6d83644d874d69c`). Git may normalize newlines.

FAISS alone still hits 24/30 and BM25 alone 21/30. Both reproduced every ordered result list from Step 4. Their median times rose from 58 to 68 ms and 170 to 205 ms respectively. Hybrid median fell 73.1% and p95 fell 76.3%. Timings vary with local CPU load, especially at the tail. After explicitly breaking tied fusion scores by corpus position, the main run (Python hash seed 23) and diagnostic replay (seed 73) returned identical ordered IDs for all 30 queries. The replay measured 976 ms median and 1,367 ms p95. These are warm retrieval measurements. The frontend normally requests expansion and generation as well.

## How the result changed

1. FastAPI imports the production retriever directly and the Streamlit compatibility module re-exports the same functions. The public lookup extracts numbered captions and quoted definitions in memory. Explicit public citations constrain candidate selection to matching metadata and recognized law titles. Missing or incorrect hints can therefore cause misses.
2. Each channel contributes its best rank across query variants. FAISS and BM25 each contribute 11 / (10 + rank). The provision match contributes twice its heading similarity or an exact citation boost. Zero-score lexical hits are ignored. Both original scores survived on 99 returned hybrid rows, up from zero.
3. The access filter runs before the reranker. The median number of pairs submitted to the cross-encoder fell from 62 to 12. Step 4 supplied 47 spans to the model, kept 46 in its top twelve and returned 44. Step 5 supplied 50 spans and returned 56 after context expansion.
4. Ranking uses the raw cross-encoder score plus half the fusion score and three times the provision match. At most three consecutive overlapping windows from the same top public law, file and provision can accompany it. They count toward the original eight-result limit. They carry a continuation note without an invented model score. Across 196 returned rows, 48 were marked as context. The directly scored rows retained in the final lists covered 48 spans. The other eight spans appeared only in continuation rows.

The [diagnostic replay](step5-diagnostics.json) compares different orderings of the same shortlist. Rows marked "blend" use the in-memory model scores before expanding context. The eight-candidate replay truncates the same shortlist and reuses its logits, so it measures ranking only. Twelve retains more alternatives for unfamiliar questions and supports the API's maximum requested count.

| Ordering | Hit@1 | Spans in first eight |
|---|---:|---:|
| Step 4 final | 20/30 | 44/56 |
| Step 5 fusion alone | 25/30 | 50/56 |
| Cross-encoder alone on fused shortlist | 22/30 | 50/56 |
| Blend on first 8 candidates | 26/30 | 50/56 |
| Blend on up to 12 candidates | 26/30 | 50/56 |
| Final with continuations | 26/30 | 56/56 |

The theft and private-company definitions moved from absent to first. Company formation moved from absent to third. Only the question about bailable versus non-bailable offences regressed. Its first labeled passage dropped from third to fifth. Other remaining non-first hits were the punishment for qatl-i-amd and the child-employment question, both second. Continuations can displace other useful passages and the labels cover only reviewed evidence. Keep these trade-offs in mind for comparative questions.

## Confidence and rejection

Raw cross-encoder logits below -4 are dropped. A leading logit below 1 permits weak sources for review but blocks answer generation, as does an empty result. High retrieval confidence requires a raw score of at least 4, supporting rank or provision evidence, and no runner-up within one ranking point. These rules and the displayed relevance scale are model-specific heuristics, not probabilities. In the replay all 22 high-confidence results had a first-place hit, as did four of eight medium-confidence results. The old rule labeled 14 of the 20 first-place hits low and two of the three misses high.

The [additional checks](step5-validation.json) were defined separately from the frozen benchmark. The development set went from 5/11 to 11/11. The second set went from 7/14 to 13/14. All twelve positive questions retrieved the expected PDF and section, including family-law cases. Twelve of thirteen unsupported queries returned nothing, up from zero. A Japanese income-tax question still returned four weak sources. It counts as a failure even though the generator guard prevents an answer. The samples are small, locally authored and use section-level checks. Step 4 scores for both sets were visible during development. Independent, blind calibration and multilingual evaluation remain open.

## Verification and scope

- Both Python 3.11 and 3.13 passed 33 unit tests. Replacing Unicode arrows in two ingestion log messages also fixed the Windows default-encoding failure. All 13,044 public passages were reverified without rebuilding any index.
- The Next.js production build passed. FastAPI TestClient with the existing local API dependencies and a temporary user database checked health, public sources and continuations, rejection with generation requested, anonymous firm denial, and synthetic firm and combined searches. The latter used in-memory synthetic vectors and excluded foreign-firm and admin-only rows for a regular user. No private documents or live provider calls were used.
- The retriever enforces the passed role and firm identity. Signup still needs independent membership authorization before private rollout. Index refresh after firm ingestion, generated-answer citation correctness and live deployment remain unverified.

## Reproduction

Run from the repository root with the project environment, existing Step 4 public indexes and cached models. Choose fresh output paths to preserve committed reports.

```powershell
python -m unittest discover
python -m tests.verify_public_index
python evaluation.py --no-generate --top-k 8 --json-out reports/recheck.json
python -m tools.retrieval_audit benchmark
python -m tools.retrieval_audit dev
python -m tools.retrieval_audit holdout
npm.cmd --prefix frontend run build
```

The diagnostics also accept `--json-out` and `--source` pointing to a directory containing the original retriever from Step 4 commit `368a592`. The public indexes are unchanged.
