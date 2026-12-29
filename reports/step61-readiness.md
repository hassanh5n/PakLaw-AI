# Step 6.1 local runtime and retrieval readiness

**Keep PyTorch in production. Budget at least 1 GiB for one backend process with this workload.** This is a planning estimate for a small vault. Larger firms, large PDFs, multiple workers or simultaneous uploads warrant more capacity and separate measurements. Neither runtime demonstrated a safe 512 MiB operating envelope.

## Scope and evidence

The starting point was GitHub production `7d94d824e1ac48ebd471601f9da7f029e2728937`. Performance measurements used Windows, Python 3.13.7, CPU, two inference threads, the local model snapshots, the same eight PDFs and the original three index files. The evaluator, evidence judgments and index hashes match Step 6. No live vault or account database was used. Expansion and generation were disabled. These measurements do not establish answer correctness or Linux container memory consumption.

- [Fresh Step 6 run](step61-baseline.json) and [final PyTorch run](step61-production.json) contain the first independent run of each group, including all ranks, scores, controls and hashes.
- [Runtime comparison](step61-runtime.json) records per-run summaries and timings in question order, pooled metrics, deltas against the fresh baseline, API memory samples and the separate confidence and extra-query audit. The keys `base`, `final` and `ort` identify Step 6, optimized PyTorch and experimental ONNX.
- [Step 4](step4-comparison.md), [Step 5](step5-comparison.md) and [Step 6](step6-verification.md) provide historical comparisons and operational requirements. The existing local Step 6 report in `tmp/step6/public.json` matched all 90 fresh result lists including scores.

## Retrieval

| Hybrid at eight | Step 4 | Step 6 | Step 6.1 | FP32 ONNX |
|---|---:|---:|---:|---:|
| First hit | 20/30 | 26/30 | 26/30 | 26/30 |
| Any hit | 27/30 | 30/30 | 30/30 | 30/30 |
| Reviewed spans | 44/56 | 56/56 | 56/56 | 56/56 |
| Empty off-topic searches | 0/3 | 3/3 | 3/3 | 3/3 |
| Precision | 11.67% | 16.25% | 16.25% | 16.25% |
| Mean passage recall | 83.61% | 100% | 100% | 100% |
| MRR | 0.7556 | 0.9178 | 0.9178 | 0.9178 |
| nDCG | 0.7378 | 0.9372 | 0.9372 | 0.9372 |

The 86.7% first-hit rate is 26/30 rounded. The four other questions still miss at rank one. Each final run reproduced 90/90 ordered ID lists, relevance grades and weak flags. FAISS-only and BM25-only still hit 24/30 and 21/30 respectively. A separate replay captured the actual confidence function and pre-rerank pair counts. The 30 hybrid questions retained 22 high and eight medium decisions and 295 pairs. Controls stayed low. All eight additional checks passed on each runtime, including four expected source and section matches and four empty unsupported results. These are small regression checks chosen before optimization and kept outside the frozen metrics.

Batching changed 28 returned cross-encoder scores per PyTorch run by at most 2.63e-6 and displayed relevance by at most 1.54e-7. Returned FAISS and BM25 scores were identical. ONNX changed 131 returned logits and 285 FAISS scores by at most 5.73e-6 and 4.18e-7 respectively. Its maximum relevance delta was 2.95e-7. Exact equivalence on future borderline scores cannot be inferred.

## Latency

Three fresh processes per configuration each ran the unmodified evaluator at eight results with one warmup per method. Each pooled figure uses 90 timed observations per method, median and nearest-rank p95, in milliseconds. Each question contributes three observations.

| Warm retrieval | Step 6 median / p95 | Step 6.1 median / p95 | FP32 ONNX median / p95 |
|---|---:|---:|---:|
| Hybrid | 967.5 / 1727.6 | 845.5 / 1430.4 | 750.1 / 952.2 |
| FAISS only | 67.4 / 177.3 | 77.1 / 127.6 | 29.5 / 41.0 |
| BM25 only | 189.1 / 321.4 | 6.7 / 10.2 | 6.0 / 8.4 |

| Hybrid median / p95 (ms) | Run 1 | Run 2 | Run 3 |
|---|---:|---:|---:|
| Step 6 | 908 / 1033 | 998 / 1722 | 1127 / 1782 |
| Step 6.1 | 946 / 1481 | 845 / 1127 | 804 / 1558 |
| FP32 ONNX | 779 / 1004 | 751 / 867 | 720 / 1058 |

Hybrid median fell 12.6% and p95 fell 17.2% in the final comparison. FAISS-only median rose 9.7 ms. Its query inference now takes a lock and its exact search is unchanged. Machine load and CPU speed varied. The initial optimized trial measured 660 / 949 ms pooled before final rechecks. Even the direction of the ONNX latency advantage changes with that comparison. Historical hybrid times were 3766 / 5107 ms in Step 4, 1014 / 1211 ms in Step 5 and 996 / 1523 ms in the saved Step 6 run. The final p95 remains higher than the single Step 5 observation.

In a separate [paired comparison](step61-paired.json), the two retrievers shared warmed models and alternated which ran first on each question. Median / p95 changed from 1010 / 1472 to 764 / 1384 ms, with identical IDs, grades and confidence. Step 6.1 was faster on 27/30. The three slower observations were life and liberty (+209 ms), tax residency (+7 ms) and payment of wages (+433 ms). The median within-question saving was 252 ms. This additional pass measures latency only because both indexes are resident together.

## API memory and concurrency

Each column uses three fresh FastAPI TestClient processes. The public scenario runs a cold search, ten repeats over five questions, a one-second idle period and three synchronized pairs. The private scenario starts with temporary accounts and a 72-page, 135-passage synthetic PDF, then five replacements, a second firm, an admin-only file and combined search. Mixed use runs sequential public searches before the same private workload. The profiler reads Windows current and peak working set. Each peak is cumulative within one process. Counters include the test harness, shared pages and allocator retention. A drop in the current working set can reflect OS trimming.

| MiB | Step 6 | Step 6.1 | FP32 ONNX |
|---|---:|---:|---:|
| Python with profiler imports, public | 17.4 | 17.7 | 17.6 |
| API imports, public | 85.1 | 84.8 | 85.3 |
| Eager startup, public | 393.7 | 392.0 | 388.7 |
| First public search peak | 588.7 | 562.8 | 462.2 |
| Sequential public peak | 605.6 | 577.7 | 472.0 |
| Public idle | 602.2 | 577.1 | 472.0 |
| Two simultaneous public requests, peak | 663.3 | 592.8 | 472.4 |
| Private first ingestion peak | 637.8 | 475.4 | 410.2 |
| Private through five replacements, peak | 691.2 | 519.3 | 423.0 |
| Private then combined search, peak | 797.4 | 588.5 | 497.1 |
| Ingestion after public search, peak | 836.9 | 580.0 | 493.8 |
| Mixed scenario peak | 836.9 | 583.7 | 495.4 |
| Mixed scenario final idle | 713.1 | 576.3 | 495.4 |

The mixed peak fell 30.3%, first private ingestion peak fell 25.5% and concurrent public peak fell 10.6%. Across the three scenarios the largest observed PyTorch peak fell from 836.9 to 592.8 MiB. An earlier optimized trial peaked at 591.2 MiB in public, 475.3 MiB on first ingestion and 585.6 MiB in mixed use. Startup still accounts for about 392 MiB before the public corpus and first model activations. With a 1 GiB process budget, the largest final observation leaves about 431 MiB untested headroom. This estimate assumes one worker and excludes the host OS and other services.

On public repeats one through ten, current memory moved from 597.1 to 602.2 MiB before and 570.0 to 577.1 MiB after. The final three optimized samples stayed within 0.4 MiB. On the private process the high-water mark rose from 518.8 to 519.3 MiB over five replacements versus 688.5 to 691.2 before. These bounded checks cannot rule out long-term growth.

Cold public API searches took 2823 and 1092 ms in the two baseline processes, 1218 and 1385 ms after optimization, and 1080 and 1698 ms with ONNX. Process startup times varied sharply. The three-run medians were 13.42, 11.66 and 2.71 seconds respectively, including a 110.43-second baseline outlier in the raw data. No startup speedup is claimed for PyTorch. The ten warm public requests had median latencies of 933, 653 and 595 ms. All concurrent responses matched sequential IDs and confidence. Median completion time for both requests was 1753, 1238 and 1283 ms across three pairs. Queueing remains visible in the individual times.

The first upload in the private and mixed scenarios took 4.00 and 4.19 seconds at Step 6, 3.30 and 3.84 after optimization, and 4.26 and 3.42 with ONNX. These individual times include extraction, indexing and publication. The initial adjacent-batch implementation had taken 6.99 and 4.99 seconds in the last check before grouping by length.

To isolate padding costs we rotated the following three strategies on a single warmed encoder, using the same 135 texts. These are encoding-only times with length sorting inside each call to Sentence Transformers. The final builder performs its own window sort, letting other requests acquire the lock between batches. Run `python -m tests.verify_runtime --timings` to repeat this experiment.

| Batch / sorting window | Three observations (ms) | Median ms |
|---|---|---:|
| 64 / all 135 | 5159, 4414, 4691 | 4691 |
| 8 / adjacent 8 | 6204, 4971, 5947 | 5947 |
| 8 / 64 | 3871, 3429, 3032 | 3429 |

## Changes and remaining costs

- Search and ingestion share one lazy embedding instance in a process. A reentrant lock protects cold construction, query encoding, each ingestion batch and cross-encoder prediction. It excludes query expansion and answer generation. No code takes a vault lock while holding the inference lock. Multiple requests can queue, and latency can rise with concurrency. Separate worker processes each maintain their own weights and caches.
- The two model identities, float32 weights, 384-dimensional normalized vectors and exact FAISS inner-product search are unchanged. Reranking processes four pairs per batch instead of up to twelve at once. The candidate budget stays twelve, both channel depths stay 25, and search variants, fusion, provision matching, relevance thresholds, access checks and continuation limits stay intact.
- Existing Okapi pickles load into per-term arrays of document IDs and counts. Scoring retains original IDF values, normalization, repeated terms, float64 operation order and the existing float32 sort. Loading the pickle still has a transient cost. In an isolated Python probe the working set went from 26 to 88 MiB after unpickling, peaked near 104 during conversion and settled near 50 after releasing the original. Reusing the original string objects retained about 83 MiB because they kept Python allocation arenas alive.
- The public cache is separate. At most two firm directories retain one revision each. Cache access still checks the vault lock, publication marker and revision. A changed revision replaces the old entry on the next read. Eviction costs disk I/O and the count cap does not bound the bytes in a large firm.
- Indexing groups passages of similar length in 64-row windows, encodes eight at a time and restores the original order before adding each window to FAISS. BM25 construction streams tokens one passage at a time. Source metadata, validation, backups, staged publication and rollback remain. Large PDFs can expand substantially, every revision still re-embeds retained passages, and multiple uploads can hold input bytes or metadata concurrently.
- The Windows two-writer test exposed a transient extended-path prefix mismatch during initial directory creation. A standalone reproduction observed one mismatch in 350 races. The resolver now recomputes both paths once and still requires equality. Persistent redirects are rejected. The Python 3.11 two-writer regression passed 100 consecutive runs after the fix.

## Verification and adoption

Both Python 3.13.7 and 3.11.0 passed all 62 tests, including the seven API tests with no skips and six new runtime tests. The existing prediction mocks now accept the explicit batch size. Real inference ran on 3.13. The 3.11 compatibility suite uses stand-ins. The Next.js production build passed. Public re-extraction verified 13,044 passages and 12,716 location hints against eight PDFs. Across 99 query variants, all 1,291,356 BM25 scores were exactly equal. On the 135 synthetic passages, the largest absolute coordinate change against Step 6 embedding batches was 9.69e-8 or less, with minimum corresponding vector dot product 0.99999994.

The API profiler verified shared model identity, fresh replacements, both firms, admin and member visibility, and local combined retrieval. The suite also covered denied uploads, revocation, stale caches, interrupted publication, rollback and rejection of provider calls for private requests. Synthetic PDFs exercised real FAISS and BM25 publication with real models. No existing index was rebuilt.

ONNX Runtime 1.22.1 ran CPU FP32 graphs exported locally at opset 17 with the original tokenizers, embedding pooling and normalization, and raw reranking logits. The graphs used dynamic batches and sequence lengths, with model limits of 256 and 512 tokens. Export emitted an attention-mask tracing warning. The measured memory reduction merits further testing, but the largest final peak was 497.11 MiB, leaving under 15 MiB at 512 MiB. The earlier adjacent-batch mixed test reached 512.07 MiB. The export and tokenizer path has only local coverage, and the speed advantage varied. Keep the adapter, libraries and graphs outside the application. No quantization, model replacement or dependency change was made to production.

## Reproduction

Run from the repository root with the public LFS files, cached models and matching dependencies. All API scenarios use a fresh temporary database and temporary copies of the public indexes. Run each command separately to avoid overlapping timed work. For a historical baseline, use a separate checkout of Step 6 with the same assets and copy in the profiling and audit tools from this change. Use `base` there and `final` on Step 6.1. Keep both sets of outputs together for comparison. Git newline conversion can change source hashes.

```powershell
$env:HF_HUB_OFFLINE="1"
$env:TRANSFORMERS_OFFLINE="1"
$env:OMP_NUM_THREADS="2"
$env:MKL_NUM_THREADS="2"
$env:PYTHONHASHSEED="23"
$env:PYTHONUTF8="1"
$env:PYTHONPATH="$PWD\.local-backups\api313"
$python=".\.venv\Scripts\python.exe"
$tag="final"
foreach ($i in 1..3) {
    & $python -B evaluation.py --no-generate --top-k 8 --json-out "tmp/step61/$tag$i.json"
}
foreach ($scenario in "public","private","mixed") {
    & $python -B -m tools.profile_runtime $scenario "tmp/step61/$tag-$scenario.json"
}
& $python -B -m tools.audit_runtime "tmp/step61/$tag-audit.json"
& $python -B -m tests.verify_runtime
& $python -B -m tests.verify_public_index
& $python -B -m unittest discover -v
$env:PYTHONPATH=""
.\.local-backups\compat311\Scripts\python.exe -B -m unittest discover -v
$env:NEXT_TELEMETRY_DISABLED="1"
npm.cmd --prefix frontend run build
```

For the paired timing pass, place the trusted Step 6 `core/retriever.py` in `tmp/step61/step6/` and run `python -B -m tools.audit_runtime tmp/step61/paired.json --paired-with tmp/step61/step6` using the same Python 3.13 environment. For the optional experiment use an isolated dependency directory. The host environment already supplied NumPy, tokenizers and the transformer stack.

```powershell
& $python -m pip install --target tmp/step61/optional --only-binary=:all: --no-deps onnx==1.18.0 onnxruntime==1.22.1 flatbuffers==25.2.10 protobuf==5.29.5
$env:PYTHONPATH="$PWD\tmp\step61\optional;$PWD\.local-backups\api313"
& $python -B -m tools.onnx_experiment export
foreach ($scenario in "public","private","mixed") {
    & $python -B -m tools.profile_runtime $scenario "tmp/step61/ort-$scenario.json" --onnx
}
foreach ($i in 1..3) {
    & $python -B -m tools.onnx_experiment evaluate "tmp/step61/ort$i.json"
}
& $python -B -m tools.onnx_experiment audit tmp/step61/ort-audit.json
& $python -B -m tools.compare_runtime tmp/step61 tmp/step61/comparison.json --onnx
```

Without the ONNX experiment omit `--onnx` from the comparison command. Model files and optional packages stay under ignored `tmp/`. No hosting tests or configuration changes were part of this step.
