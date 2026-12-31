# Legal reasoning and context

The starting point was local production commit `cd847a7`. The GitHub production branch was at `a2afa55`. Before implementation, replaying the saved answers reproduced [the earlier report](step7-answers.json) byte for byte. A separate live baseline used six fictional scenarios. The production retriever, frozen questions, labels, scoring formulas and indexes were unchanged.

## Measured results

[The comparison file](step8-answers.json) contains the per-question scores and fictional responses. Both versions used Groq's `openai/gpt-oss-20b` with public or fictional data only.

| Measure | Before | After |
|---|---:|---:|
| Answerable fictional scenarios with cited answers | 3/5 | 5/5 |
| Unsupported fictional fee requests declined | 1/1 | 1/1 |
| Unsupported public-passage challenges declined | 4/4 | 4/4 |
| Public questions answered, including partial | 8/10 | 7/10 |
| Supported / partial / unverified | 2 / 6 / 2 | 2 / 5 / 3 |
| Labelled spans in cited passages | 12/16 | 11/16 |
| References outside the source array | 0/11 | 0/12 |
| Answers with physical PDF pages | 8/8 | 7/7 |
| Mean term coverage on answered questions | 91.7% | 95.2% |
| Mean term coverage across all ten questions | 73.3% | 66.7% |

Coverage improved on the fictional exception and comparison questions. Both deadlines appeared with their own source. Where the decisive fact was missing, the response presented both branches. These are development tests, and some answers closely follow the source wording. The counts measure response coverage. They do not establish reasoning accuracy or legal correctness.

The public annual-meeting draft combined timing rules from the main text and a schedule. The reviewer rejected the draft. It returned a verdict without a reason, so the exact cause is unknown. The arrest and homicide questions were also withheld. The decrease in public coverage matters even though the mean term score among the remaining answers increased.

### Evidence and limitations

- Claims begin with a source selection. Drafting distinguishes conditions, alternative tests, definitions, comparisons and timing. The reviewer checks claim support separately from qualifications in neighboring passages.
- A named law or provision narrows eligible generation sources while preserving original ranks. This depends on recognizable titles in the retrieved results. Missing sides of explicit comparisons cause a partial response. The API's optional `scope_note` identifies omitted provisions and points to passages with potential conditions or additional clauses.
- Deadline checks bind the amount to the original time unit and working-day qualifier. Numeric conversions accept a limited set of English cardinal forms. The original quotation is preserved. This check cannot determine whether two deadlines have the same trigger.
- The income-tax response included three alternatives. The company-definition summary still omitted details on joint holders. The wage response described an exemption more broadly than the cited passage. The partial-answer UI opens the cited text for express exception wording and asks readers to check eligibility. Clients consuming just the summary can still miss restrictions. Exact text matching and automated review do not guarantee that a paraphrase is complete.
- The test design used the same ten public questions as before. Five public prompts received further definition or timing guidance after a first run. Only those five were regenerated. Three previously blocked drafts became eligible for their first review after validating quoted defined terms, repeated quantities and numeric time equivalents. They kept their original draft text apart from verified definition punctuation. No reviewer rejection was overridden. No service failure was scored as an abstention. The trial resumed an interrupted provider request.
- The baseline for the fictional cases used the previous generator. An intermediate trial still withheld two answers. The source-first revision returned all five. A separate diagnostic examined the two withheld examples. This small sample informed the changes, so these results need independent validation. Timings in the JSON include split review calls and are unsuitable for a latency comparison.

## Retrieval and security

All 90 ranked lists and scores matched the [frozen retrieval baseline](step61-production.json). Hybrid Hit@1 remained 26/30 and Hit@8 remained 30/30. All 56 evidence spans were present. Precision@8 was 0.1625, recall@8 was 1.0, MRR@8 was 0.91778 and nDCG@8 was 0.93721. The 41 runtime records matched [the baseline audit](step61-runtime.json) including all eight extra cases. The public index verifier checked 13,044 passages. Retrieval comparisons disabled expansion and generation.

Python 3.13 and 3.11 each passed 88 tests, including ten API tests and no skips. Local FastAPI requests used real retrieval and replayed provider decisions. All ten sample responses retained the original ranks, all twelve quotations matched the source bodies, and the three empty controls made no generation calls. React server rendering checked all thirteen API responses, including the expanded exception text. The Next.js build passed with a Browserslist data warning. No interactive browser or hosted system was tested.

Firm and combined mode continue to use local retrieval only. Public expansion was left unchanged. The earlier limitation with the retired expansion model remains. No hosting or deployment changes were made.

## Reproduce

The offline comparison reads the saved local responses under ignored `tmp/step8`. For fresh trials, use an empty directory and the same verified local models and dependencies as [the previous verification](step7-verification.md). The commands with `--live` consume Groq usage. Hosted output varies. The fictional baseline uses the previous generator extracted from the trusted local checkpoint.

```powershell
$py=".\.venv\Scripts\python.exe"
$env:PYTHONPATH="$PWD\.local-backups\api313"
$env:HF_HUB_OFFLINE="1"
$env:TRANSFORMERS_OFFLINE="1"
$env:PYTHONUTF8="1"
$env:PYTHONHASHSEED="23"
$env:OMP_NUM_THREADS="2"
$env:MKL_NUM_THREADS="2"
& $py -B -m tools.context_audit --output tmp/step8/replay.json
& $py -B -m unittest discover -v
& $py -B -m tests.verify_public_index
$run="tmp/context-repeat"
New-Item -ItemType Directory -Path "$run/legacy" -Force | Out-Null
& $py -B evaluation.py --top-k 8 --no-generate --json-out "$run/retrieval.json"
& $py -B -m tools.audit_runtime "$run/audit.json"
git show cd847a7:core/generator.py | Set-Content "$run/legacy/generator.py" -Encoding utf8
& $py -B -c "from tools import context_audit as a; from evaluation import load_module; from pathlib import Path; a.generator=load_module('generator',Path('$run/legacy')); a.run(Path('$run/before.json'))"
& $py -B -m tools.context_audit --live "$run/context.json"
& $py -B -m tools.answer_audit --directory "$run/reviewed" --live candidate
& $py -B -m tools.answer_audit --directory "$run/reviewed" --live challenges
& $py -B -m tools.context_audit --directory $run --output "$run/answers.json"
$env:PYTHONPATH=""
.\.local-backups\compat311\Scripts\python.exe -B -m unittest discover -v
$env:NEXT_TELEMETRY_DISABLED="1"
npm.cmd --prefix frontend run build
```
