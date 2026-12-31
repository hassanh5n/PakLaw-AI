# PakLaw AI retrieval baseline

Use **production hybrid** as the reference for the deployed search code. The benchmark ran locally against the production branch's public indexes. The live API, website, network latency, query expansion and generated answers are outside this measurement.

The hybrid method found a labeled passage for 23 of 30 questions in its first eight results. FAISS alone found one for 19, and BM25 alone for 13. For the first result alone, FAISS led hybrid by one question. This small sample does not establish a general ranking advantage.

## Results

| Index | Method | Hit@1 | Hit@8 | Precision@8 | Recall@8 | MRR@8 | nDCG@8 | Median | p95 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Production | Hybrid | 10/30 | 23/30 | 10.0% | 58.5% | 0.471 | 0.438 | 2,646 ms | 5,212 ms |
| Production | FAISS | 11/30 | 19/30 | 8.8% | 50.1% | 0.455 | 0.397 | 60 ms | 86 ms |
| Production | BM25 | 8/30 | 13/30 | 5.4% | 35.5% | 0.331 | 0.313 | 248 ms | 299 ms |
| Main | Hybrid | 12/30 | 25/30 | 11.7% | 73.6% | 0.537 | 0.548 | 4,630 ms | 10,507 ms |
| Main | FAISS | 9/30 | 19/30 | 9.2% | 59.2% | 0.425 | 0.449 | 56 ms | 132 ms |
| Main | BM25 | 7/30 | 19/30 | 8.3% | 55.8% | 0.359 | 0.390 | 161 ms | 213 ms |

The same questions map to 54 question–passage pairs across 20,637 production passages and 43 pairs across 11,354 local passages. The production index contains smaller passages. The local hybrid run found two additional targets in the top eight, both for income-tax questions. Replaying the old local hybrid rankings using the new labels also gives 25 hits, down from 29 under the previous scoring rule.

## Failure cases worth tracking

- All three methods missed the targets for valid contracts, theft definitions and cheating on both indexes. Production hybrid ranked the labour PDF first for the contract question and the criminal procedure PDF first for both Penal Code questions.
- Production BM25 ranked the target for life and liberty first, and production FAISS ranked the private-company definition first. Hybrid missed both within eight results. Check for these losses when revising ranking.
- Hybrid returned legal passages for **all three off-topic controls** on both indexes. The controls are excluded from the 30-question averages. For cake, weather and sorting, production returned 8, 7 and 3 results respectively. Of these, 6, 4 and 2 lacked a low-confidence flag.

## What the numbers mean

- The same 30 English public-law questions were used on both indexes. Scores are macro averages over questions. A target is a distinct passage containing at least one reviewed span in the exact source PDF. The evaluator resolves these IDs before running the methods. Repeated IDs take up a rank but receive credit only once.
- **Hit@1** and **Hit@8** count questions with at least one target in the first one or eight results. **Precision@8** divides the target count by eight even for short result lists. Most questions have only one target, making 12.5% the best possible precision for those questions.
- **Recall@8** divides by all labeled passages for the question. **MRR@8** averages the reciprocal rank of the first target, with zero for a miss. **nDCG@8** discounts hits by rank and uses the ideal ordering of all known targets up to eight.
- Times are warm retrieval calls on this machine. Each method was warmed with a separate query, and the order rotated across questions. The p95 is the 29th fastest of 30 calls. Hardware load affects timing. Compare rankings and latencies separately.
- **Limits** include incomplete judgments, overlap between chunks, and a small, previously used development set. Both indexes have eight PDFs, but the questions cover seven. There are no family-law or firm-only labels. These figures measure recovery of selected passages. They cannot establish the accuracy of a legal answer.
- The span set was kept fixed during scoring. For example, the production result at rank 7 on the residence question contains a related continuation outside the selected spans. It earns no credit here. Review additional passages independently before changing the labels and rescore every method together.

## Reproduction

The local production branch and the local tracking reference for the Space both pointed at `780fcd8` when inspected. The production Dockerfile starts FastAPI with `core/retriever.py`. The frontend asks for eight results with expansion and answers enabled. The benchmark uses the same cutoff and disables the two Groq features to isolate retrieval.

The production snapshot was extracted without switching branches. All three public binaries from `origin/production` at `4ffacdf` matched the SHA-256 values in the production Git LFS pointers. The main run used the current working tree and local index. The committed retrievers match across branches, while the working tree includes the Step 2 model-loading changes. Passage boundaries differ, so raw IDs and precision across indexes are not interchangeable.

Use the project's Windows environment and cached models. The local snapshot is under the ignored `indexes/step3-production` directory. For a fresh clone, point `--project-root` at a trusted checkout of production with its Git LFS files downloaded and omit the explicit `--index-root` override.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:OMP_NUM_THREADS = '4'
$env:MKL_NUM_THREADS = '4'
.\.venv\Scripts\python.exe evaluation.py --no-generate --top-k 8 --project-root indexes/step3-production --index-root indexes/step3-production --json-out reports/recheck-production.json
.\.venv\Scripts\python.exe evaluation.py --no-generate --top-k 8 --json-out reports/recheck-main.json
```

Both runs used the Step 1 CPU environment. The Space uses a different Python and package stack. The cached model revisions were `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` for all-MiniLM-L6-v2 and `233902d25c440f23af6f7d6e94d2946bac0bee0a` for ms-marco-MiniLM-L-6-v2. The [production JSON](step3-production.json) and [main JSON](step3-main.json) include library versions, observed thread counts, warmup times, file hashes, labels and all ranked results. Unmeasured generation values are null.

## First labeled passage by question

Each number is a rank from 1 to 8. A dash means the first eight results contained no labeled passage. The main column uses hybrid retrieval.

| Question | Production hybrid | Production FAISS | Production BM25 | Main hybrid |
|---|---:|---:|---:|---:|
| What makes an agreement a valid contract under the Contract Act 1872? | — | — | — | — |
| Who is competent to contract under Pakistani contract law? | 1 | 1 | 1 | 2 |
| Is an agreement restraining marriage valid under the Contract Act? | 2 | — | 3 | 1 |
| Which constitutional right protects life and liberty in Pakistan? | — | — | 1 | — |
| What safeguards are available after arrest under the Constitution of Pakistan? | 3 | — | — | 2 |
| What does Article 19 say about freedom of speech and press in Pakistan? | 1 | 1 | 1 | 1 |
| What does the Constitution say about equality of citizens before law? | 1 | 1 | 1 | 1 |
| What is the constitutional right to education for children in Pakistan? | 3 | 2 | 1 | 5 |
| When can property be compulsorily acquired under the Constitution of Pakistan? | 4 | — | 1 | 1 |
| How is theft defined under the Pakistan Penal Code? | — | — | — | — |
| What is the punishment for theft under PPC section 379? | 2 | 3 | — | 1 |
| What is the punishment for qatl-i-amd under the Pakistan Penal Code? | 1 | 2 | — | 6 |
| What is cheating under section 415 of the Pakistan Penal Code? | — | — | — | — |
| What amounts to criminal breach of trust under PPC section 405? | 1 | 1 | — | 1 |
| How does PPC section 499 define defamation? | 1 | 1 | — | 1 |
| What is a cognizable offence under the Code of Criminal Procedure? | 3 | 8 | — | 5 |
| When may police arrest a person without warrant under CrPC section 54? | 1 | 1 | 3 | 1 |
| What is the difference between bailable and non-bailable offence under CrPC? | 1 | 1 | 1 | 2 |
| When should bail be granted under section 496 of CrPC? | 3 | 3 | — | 4 |
| What is a private company under the Companies Act 2017? | — | 1 | — | — |
| How can a public, private, or single member company be formed in Pakistan? | 3 | — | 4 | 7 |
| What are the duties of directors under the Companies Act 2017? | 4 | 1 | — | 5 |
| When must a company hold its annual general meeting under the Companies Act? | 4 | 3 | — | 1 |
| How is taxable income calculated under section 9 of the Income Tax Ordinance 2001? | 3 | 5 | 2 | 1 |
| What salary income is chargeable to tax under the Income Tax Ordinance? | 1 | 1 | 1 | 1 |
| Who is required to furnish a return of income under section 114? | — | — | — | 2 |
| When is an individual treated as resident in Pakistan for income tax purposes? | — | — | — | 2 |
| When must wages be paid under the Payment of Wages Act? | 6 | — | — | 4 |
| Can an employer pay wages below the minimum rate of wages? | 1 | 1 | 2 | 1 |
| What does the Employment of Children Act say about prohibited child labour? | 5 | 3 | — | 5 |
