# GitHub branch comparison

GitHub's default branch is `main` at `76961af`. The remote `production` branch and the head reference for [pull request #1](https://github.com/hassanh5n/PakLaw-AI/pull/1) both point at `a2afa55`. The head reference alone cannot confirm the PR's current status or base branch. Comparing the two remote branches from their common ancestor `bccd065` found four commits unique to main and fifteen unique to production.

A local merge preview found five conflicts. It used a temporary object directory and left the index, working tree, branches and GitHub settings untouched. The conflicts already existed between the two remote checkpoints before the local multilingual work.

| Path | What needs review if the branches are consolidated |
|---|---|
| `.gitignore` | Preserve exclusions for accounts, private files, indexes and backups. The main branch also ignores the application directories `core/`, `frontend/` and `backend/`. Remove those directory-wide exclusions when tracking the full application. |
| `README.md` | Retain the production metadata and incorporate the useful parts of the main documentation after checking setup instructions against the current code. |
| `app.py` | Keep production access controls and language handling. Compare the earlier Streamlit startup changes, including lazy imports and configuration loading. |
| `requirements.txt` | Reconcile the dependencies used by both entry points and check both Python environments. |
| `retriever.py` | Keep the production compatibility wrapper and the shared implementation in `core/retriever.py`. Review older startup behavior against `core/inference.py`. |

The main branch also contains startup tests, an older model loader and ingestion changes that Git may combine automatically. They need compatibility checks. Accepting one side wholesale risks losing documentation, access controls or startup behavior.

## Local integration

The separate branch `integration/reconcile-main` combines local `production` at `fde98f7` with GitHub `main` at `76961af`. It includes the three local commits beyond GitHub `production`. Both histories are retained. The remote branches and original pull request are unchanged.

The merge keeps the tracked application directories and private storage exclusions, adds local environment exclusions, and preserves the README metadata with updated setup instructions. Streamlit shares one warmup across sessions and supports explicit retry. It keeps the existing root configuration load, session validation, protected upload path and multilingual UI. Startup does not provision demo users. The compatibility modules use the shared retrieval and inference code and bounded index builder. Streamlit dependencies are pinned separately from FastAPI. The unused text splitter is omitted.

### Local checks

- Python 3.13 passed 91 tests in the Streamlit environment and all 12 API tests in a separate process with the backend dependencies. Loading the older API Starlette package in the Streamlit process failed at import. The [setup instructions](../README.md) keep them separate.
- Python 3.11 passed 99 tests, including the API and concurrent model loading checks. Four Streamlit tests were skipped in this backend environment and passed on Python 3.13.
- The frontend build and Streamlit environment dependency check passed.
- Public index verification covered 13,044 passages. The offline evaluation matched all 90 pre-merge English records after removing elapsed retrieval time. Hybrid retrieval hit 30/30 at eight and 26/30 at one. All three unrelated controls stayed empty.
- The offline language audit matched the saved Urdu and Roman Urdu results in full. Each had 30/30 at eight, 27/30 at one and 56/56 spans. See the [multilingual report](step9-verification.md) for the development set limitations. No live generation calls were needed.

The [GitHub pull request workflow](https://docs.github.com/en/pull-requests/get-started/pull-request-quickstart) compares the selected source and base. A future review should use the resolved branch as its source after checking deployment triggers. The original branch comparison can still show conflicts until its refs change.
