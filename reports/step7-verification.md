# Step 7 · Answer quality and citation verification

Starting point was GitHub production and local HEAD at `a2afa550ed8fb6798f92f536e3ae483c34ab42c8`. All runs used the existing local index. No deployment, hosting changes or index rebuild.

## Baseline established before implementation

- Repeated the frozen 30 questions, three search methods and three controls with expansion and generation off. All 90 ranked lists including scores matched [Step 6.1](step61-production.json).
- Groq returned HTTP 404 for the previous default `llama-3.1-8b-instant`. It was absent from the available model list. For a working comparison, both the **unchanged old generator** and the new one used `openai/gpt-oss-20b` on Groq. See [Groq's replacement notice](https://console.groq.com/docs/deprecations) and [structured outputs](https://console.groq.com/docs/structured-outputs). This compares the two pipelines with a common model. The old settings used temperature 0.1, the new ones use 0.
- The old generator returned all seven deliberately bad plain-text completions verbatim in a mock test. These included a fabricated source, quotation, deadline and outcome. It also exposed simulated provider error details. Mocked rows marked public by corpus but restricted by access level reached the provider stub. No private text was used.
- For the online comparison, selected ten existing questions across seven PDFs. The question order and public passages were fixed before modifying the generator. These are development examples. There was no blinded legal review or independent test set. Raw answers stay in ignored local storage.

## Measured answer results

See [the case-level report](step7-answers.json). The live candidate drafts and review decisions were replayed through the final deterministic checks. No refusal was retried for a more favorable answer. Initial rate limits required resuming unfinished baseline requests.

| Measure | Old generator | Step 7 |
|---|---:|---:|
| Questions with substantive text | 10/10 | 8/10 |
| Questions citing at least one labelled passage | 10/10 | 8/10 |
| Labelled spans present in the cited passages | 16/16 | 12/16 |
| Out-of-range numbered references | 0/57 | 0/11 |
| Answers with physical PDF page references | 0/10 | 8/10 |
| Claims paired with the exact indexed passage body | Unstructured | 11/11 |
| Mean benchmark answer term coverage, all questions | 95.0% | 73.3% |
| Mean term coverage, answered questions | 95.0% | 91.7% |
| Median characters, answered questions | 1,623.5 | 430 |

Two responses were supported, six marked partial and two withheld as unverified. Of the eight answers displayed, all eight referenced labelled evidence. The two withheld responses account for the four missing spans. The median recorded live candidate generation time was 1,486.5 ms, excluding retrieval and pacing. The old generation timing was not captured. The recorded latency predates the final offline checks.

The audit counts both square and lenticular brackets, including repeated references. It uses the existing evidence spans and answer-term scorer. A refusal gets zero answer-term credit. A reference can be in range and still support the wrong claim. A passage can contain an expected term absent from the answer, and metadata can affect term coverage. These measures cannot establish legal correctness.

### Review findings

- The old output sometimes cited several passages while overstating what the excerpts established. One answer generalized from excerpts to the entire Constitution. Another mixed conditions from different provisions in a bail comparison.
- In an early trial, model-written quotes sometimes merged windows or changed words. The server now supplies the indexed text, physical page range, law title and provision when available. A quotation reproduces the retrieved passage body after stripping the search heading and outer whitespace. PDF extraction errors can remain.
- In the final live sample, the draft for case 12 relied on a passage ending mid-proviso and was withheld. The reviewer accepted case 05 with a neighboring source containing the right digits as footnotes. The final clause check rejected that draft on replay. Case 27 gave one of several tests and was downgraded from supported to partial on replay. The report preserves the earlier live statuses. No generated legal text was substituted.
- Some qualifications still require the reader to inspect the source. For example, the company definition omitted a qualification in the next passage. Conservative warnings can also appear on complete answers. The checks flag possible exceptions and enumerated alternatives in the retrieved portion of a provision. They cannot detect all omissions, changes of meaning or amendments.
- On four additional live challenges with a real but insufficient public passage, all four returned unsupported. The questions requested an absent filing fee, another jurisdiction's rule, a fabricated citation and a guaranteed prediction. All three unrelated retrieval controls returned no evidence with zero generation calls. The seven mocked bad prose responses were blocked. These tests cover specific failure modes and do not measure a general hallucination rate.

## Application behavior and limits

Public generation uses up to ten original ranks. The generator rejects mixed or ambiguous access before key lookup. It validates response shape, rank, weak flags, explicit provisions, numbers and clause references, then asks the same model in a separate call to check the claims against cited evidence and nearby windows. Each call has a 25-second SDK timeout with automatic retries disabled. A second call adds latency, token use and rate-limit exposure. The reviewer can repeat the drafting model's mistakes.

The existing text answer remains available. The API also returns `answer_status`, `citations` and `qualification_sources`. A citation uses a one-based position in the unmodified sources array. Qualification positions are reading suggestions. The UI labels retrieval confidence separately and shows expandable passages. It clears stale results when submitting again and hides an answer for a different question or mode.

- `supported` and `partial` include checked claims. Partial responses flag incomplete coverage or possible conditions.
- `no_evidence`, `weak_evidence`, `unsupported` and `unverified` return no proposed claims.
- `unavailable` covers missing credentials or provider failures and keeps retrieved sources visible. `disabled` skips answer generation.
- `local_only` applies to firm and combined searches, including combined results containing only public hits. External expansion remains disabled in these modes.

Only public benchmark content and synthetic questions were sent to the configured Groq service. Public queries may be sent for expansion even when answer generation is disabled. `PAKLAW_ANSWER_MODEL` overrides the generation default. Other model choices need separate testing. The independent expansion path still uses the retired model and can fall back to local variants. Changing it would require fresh ranking tests. The comparisons below deliberately disable expansion.

## Retrieval and integration checks

| Hybrid metric at 8 | Before | After |
|---|---:|---:|
| Hit at 1 | 26/30 | 26/30 |
| Hit at 8 | 30/30 | 30/30 |
| Evidence spans | 56/56 | 56/56 |
| Empty unrelated controls | 3/3 | 3/3 |
| Precision / recall | 0.1625 / 1.0000 | 0.1625 / 1.0000 |
| MRR / nDCG | 0.91778 / 0.93721 | 0.91778 / 0.93721 |
| Retrieval median / p95 in ms | 687.8 / 1204.6 | 666.8 / 835.4 |

All 90 lists matched across the fresh baseline, final run and Step 6.1. Index, evaluator and retriever hashes were unchanged. The 41 runtime records matched the [Step 6.1 baseline audit](step61-runtime.json), including confidence and weak flags. All eight additional cases passed. Public index verification checked 13,044 passages. The timing differences are single-run variation.

Python 3.13 and 3.11 each passed 79 tests, including nine API tests, with no skips. A local FastAPI test client used real retrieval and replayed provider outputs for ten cases plus three empty controls. All source ranks matched. All eleven quotations matched their API source texts. React server rendering checked all thirteen responses for citation count, labels and partial states. The Next.js production build passed with a stale Browserslist data warning. No hosted service or interactive browser session was tested.

## Reproduction from the repository root

Run in PowerShell with the verified local dependencies, models and indexes. The baseline retrieval records are already in the repository. Use a fresh directory for a new generation trial. The three commands with `--live` send the fixed public examples to Groq, require a configured key and incur provider usage. Completed responses are cached for resumption. Hosted responses may vary.

```powershell
$env:HF_HUB_OFFLINE="1"
$env:TRANSFORMERS_OFFLINE="1"
$env:PYTHONUTF8="1"
$env:PYTHONHASHSEED="23"
$env:OMP_NUM_THREADS="2"
$env:MKL_NUM_THREADS="2"
$env:PYTHONPATH="$PWD\.local-backups\api313"
$py=".\.venv\Scripts\python.exe"
$run="tmp/step7-repeat"
New-Item -ItemType Directory -Path "$run/legacy" -Force | Out-Null
& $py -B -m unittest discover -v
& $py -B -m tests.verify_public_index
& $py -B evaluation.py --top-k 8 --no-generate --json-out "$run/retrieval.json"
& $py -B -m tools.audit_runtime "$run/audit.json"
git show a2afa55:core/generator.py | Set-Content "$run/legacy/generator.py" -Encoding utf8
& $py -B -m tools.answer_audit --directory $run --live baseline --legacy "$run/legacy"
& $py -B -m tools.answer_audit --directory $run --live candidate
& $py -B -m tools.answer_audit --directory $run --live challenges
& $py -B -m tools.answer_audit --directory $run --output "$run/answers.json"
$env:PYTHONPATH=""
.\.local-backups\compat311\Scripts\python.exe -B -m unittest discover -v
$env:NEXT_TELEMETRY_DISABLED="1"
npm.cmd --prefix frontend run build
```

On the original workstation the existing local responses can also be replayed offline with `& $py -B -m tools.answer_audit --output tmp/step7/replay.json`. Keep the raw run files out of Git.
