# Urdu and Roman Urdu verification

The baseline used local production commit `3e0bd08` and the existing public indexes. The saved [language comparison](step9-languages.json) contains per-question ranks, confidence, matched spans and generation statuses. No deployment or index rebuild took place.

## Results

The 30 pairs in [the audit](../tools/language_audit.py) are translations or paraphrases of the existing questions. They use the same English evidence labels and scoring functions. All retrieval runs used the local models with external expansion disabled.

| Query script | Hit@1 before → after | Hit@8 before → after | Labelled spans before → after | Weak or empty before → after |
|---|---:|---:|---:|---:|
| Urdu | 0 → 27 of 30 | 0 → 30 of 30 | 0 → 56 of 56 | 30 → 0 |
| Roman Urdu | 7 → 27 of 30 | 8 → 30 of 30 | 17 → 56 of 56 | 29 → 0 |

All six multilingual negative controls returned zero results after the change. Six additional provision checks per script placed their target first. The vocabulary was developed using this material. These figures describe coverage on familiar questions.

A separate set of ten conversational paraphrases per script gave 6/10 Urdu and 7/10 Roman Urdu hits at eight on the first run. Adding common colloquial verbs, permissions, enforceability and function words improved that to **7/10 Urdu and 8/10 Roman Urdu**. These are now development examples too. Both scripts missed a loosely phrased arrest-rights question and a theft-definition question. The Urdu minimum-wage paraphrase also missed. A confidence rating can be wrong even when it is above the weak threshold.

All 90 English result lists, including scores, matched the fresh baseline across the three retrieval methods. Hybrid Hit@1 stayed at 26/30 and Hit@8 at 30/30, with 56/56 spans. The 41 runtime checks, off-topic controls and index hashes matched. The public verifier checked 13,044 passages. Offline replay reproduced the previous English answer report byte for byte.

## Generation and safety

- Before the change, zero of six fixed public questions produced an answer in the requested language. The generator was instructed to write in English.
- Drafting and translating together omitted important exclusions in trials. One Roman Urdu translation reversed an exception despite model approval. The final flow first checks an English draft, translates only checked statements, then reviews each pair against the original numbered evidence. English-only answers keep the two-call path. Translated answers can use three Groq calls and more quota.
- A separate-translation trial returned answers in the requested language on five of six questions. After the Roman Urdu terminology update, all three Urdu cases and two Roman Urdu cases passed the final checks. Groq returned HTTP 429 for the last Roman Urdu company-definition rerun. It remains unmeasured on the updated prompt. It is excluded from the final five results. Its earlier successful response was used only for offline integration testing. The language check measures script and common markers. No independent legal or linguistic validation was performed.
- The application checks source rank, provision, script, common numeric forms, time units and selected legal terms. It withholds a proposed answer when validation or review fails. These checks cannot guarantee equivalence. Spelling variation, idioms, complex quantities and legal qualifications remain limitations. The original passage and English summary are available for comparison.
- Search uses a local phrase vocabulary and the existing English index. It supports mixed queries, common spellings, diacritics and both Urdu and Arabic digits. It does not translate or reindex private files. Unknown terminology, non-Urdu languages written in Arabic script and short mixed queries can be misclassified. Retrieval quality on Urdu-language documents has not been established.
- Public queries can go to Groq. Private and combined requests keep local search, access checks and original query variants. They skip external generation and expansion. Unrelated untracked files were preserved.

## Using the feature

The public search selector defaults to matching the question. The optional API request field `answer_language` accepts `auto`, `en`, `ur` or `ur-Latn`. It controls the answer independently of search input. The API returns the resolved language. A translated citation has localized `text`, an `english_text` summary, the original `quote` and its one-based `source` rank. References remain in the indexed document's language.

Python 3.13 and 3.11 each passed 98 tests including 12 API tests with no skips. A local FastAPI client used actual retrieval with six recorded generation traces, five from the final check and one earlier trace. Every citation matched the indexed passage ID and text. The six empty controls made no generation calls. React server rendering checked all twelve responses. The Next.js production build passed with a Browserslist data warning. No hosted service or interactive browser was tested.

## Reproduction

Use PowerShell in the repository root. Keep raw responses in ignored local storage. The baseline modules are extracted from the trusted local checkpoint. Run the following with the installed offline models and dependencies.

```powershell
$py=".\.venv\Scripts\python.exe"
$env:PYTHONPATH="$PWD\.local-backups\api313"
$env:HF_HUB_OFFLINE="1"
$env:TRANSFORMERS_OFFLINE="1"
$env:PYTHONUTF8="1"
$env:PYTHONHASHSEED="23"
$env:OMP_NUM_THREADS="2"
$env:MKL_NUM_THREADS="2"
$run="tmp/language-repeat"
New-Item -ItemType Directory -Path "$run/legacy" -Force | Out-Null
git show 3e0bd08:core/retriever.py | Set-Content "$run/legacy/retriever.py" -Encoding utf8
git show 3e0bd08:core/generator.py | Set-Content "$run/legacy/generator.py" -Encoding utf8
& $py -B -m tools.language_audit --legacy "$run/legacy" "$run/before.json"
& $py -B -m tools.language_audit "$run/complete.json"
& $py -B -m tools.language_audit --paraphrases "$run/expanded.json"
& $py -B -m unittest discover -v
& $py -B -m tests.verify_public_index
& $py -B evaluation.py --top-k 8 --no-generate --json-out "$run/complete-retrieval.json"
& $py -B -m tools.audit_runtime "$run/complete-audit.json"
$env:PYTHONPATH=""
.\.local-backups\compat311\Scripts\python.exe -B -m unittest discover -v
$env:NEXT_TELEMETRY_DISABLED="1"
npm.cmd --prefix frontend run build
```

On the original workstation, `& $py -B -m tools.language_audit --compare tmp/step9 tmp/step9/replay.json` regenerates the comparison using saved runs. The intermediate vocabulary and live model responses are historical observations. Fresh online outputs can vary. These optional commands send only the six fixed public examples and consume provider quota. They resume completed records in the specified file.

```powershell
& $py -B -m tools.language_audit --legacy "$run/legacy" --live "$run/before-live.json"
& $py -B -m tools.language_audit --live "$run/validated.json"
```
