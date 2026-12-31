---
title: PakLaw AI
emoji: ⚖️
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# PakLaw AI

PakLaw AI searches Pakistani legal PDFs in English, Urdu and Roman Urdu. Public search can generate cited answers from retrieved passages. Firm and combined searches return local passages and keep private material out of the generation service.

## Architecture

- **Ingestion** extracts embedded PDF text with PyMuPDF, uses local OCR for image pages, preserves page and section references, and builds FAISS and BM25 indexes.
- **Retrieval** combines local query expansion, multilingual term matching, dense and lexical search, and provision lookup. A cross-encoder reranks the shortlist. Weak or missing evidence can leave a question unanswered.
- **Generation** checks public claims against source passages. Translated answers retain the original quotes and the English claim for comparison. Check the cited edition and any later amendments before relying on an answer.
- **Access control** uses bcrypt, SQLite, verified firm membership and revocable sessions. Administrators can invite users and upload documents for their own firm. Admin-only documents are restricted to administrators of that firm.

| Location | Contents |
| --- | --- |
| `app.py` | Streamlit development UI with public, firm and combined search |
| `core/` | Shared retrieval, generation, ingestion, inference and access controls |
| `model_backends.py`, `retriever.py`, `generator.py`, `ingestion/` | Compatibility imports for earlier clients |
| `backend/` | FastAPI routers, configuration, authentication and schemas |
| `frontend/` | Next.js application, React components and API client |
| `tools/`, `tests/`, `reports/` | Account management, evaluations, tests and saved measurements |

## Local setup

Run commands from the repository root in PowerShell. Use separate Python environments for Streamlit and FastAPI. Their pinned versions depend on different Starlette APIs. Use Git LFS to obtain the public PDFs and indexes if your checkout contains pointer files.

### Streamlit

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open [Streamlit](http://localhost:8501). The first session starts loading both models in the background. All sessions in that process share the same warmup. Search becomes available when both models are ready. If startup fails, check the server log and local model cache, then select **Retry loading models**.

### FastAPI and Next.js

```powershell
py -3.11 -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal with Node.js and npm installed, run the frontend.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Open [Next.js](http://localhost:3000). The frontend defaults to `http://127.0.0.1:8000`. Set `NEXT_PUBLIC_API_BASE_URL` in `frontend/.env.local` to use a different API address.

### Configuration and models

The Python entry points load the repository's local `.env`. Set `GROQ_API_KEY` there to enable public answer generation. Keep keys, account stores and firm files out of version control. Local retrieval works without a provider key.

| Setting | Default |
| --- | --- |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
| Reranking | `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| `PAKLAW_ANSWER_MODEL` | `openai/gpt-oss-20b` |
| `PAKLAW_DATA_ROOT` and `PAKLAW_INDEX_ROOT` for the API | `data/` and `indexes/` |
| `PAKLAW_USERS_DB` | `users.sqlite3` under the data root |
| `PAKLAW_ACCESS_TOKEN_MINUTES` | 60 |
| `PAKLAW_EAGER_MODEL_LOAD` | `true` |
| `PAKLAW_FRONTEND_ORIGINS` | localhost and 127.0.0.1 on port 3000 |

Embedding and reranking models load from the local cache when available. The first run may download model weights.

## Data, accounts and ingestion

### Local OCR

After installing the Python requirements, run `python -m tools.setup_ocr` once from the repository root. This downloads and verifies pinned English and Urdu [Tesseract language data](https://github.com/tesseract-ocr/tessdata_fast/tree/88169441a5a6de8aa40939d709b3db1ab4270774) in the ignored `.tessdata/` directory. For an offline machine, copy the verified directory from a trusted installation. The OCR worker uses local grayscale pixels. Ingestion never downloads OCR models or sends pages to an OCR service.

The reader uses OCR on pages with no alphabetic text after cleanup and image coverage of at least 60%. A document can contain native pages, blanks and scans. Existing searchable text takes priority. A page with a native heading over a scan, a small inset, a rotated scan or a noisy existing text layer may need manual preparation. Use clear upright scans and split large files at logical boundaries. The reader accepts up to 40 OCR pages per PDF with a 120-second OCR budget and a 20-second timeout per recognition process.

The search UI labels OCR passages and lists the affected physical pages. Check names, dates, numbers, exceptions and wording in the original scan. When the answer context includes OCR, PakLaw AI returns the sources and withholds automatic generation. Missing models or rejected scans require correction before re-ingestion. Existing indexes stay as they were until you explicitly ingest a document again. See the [OCR checks and limitations](reports/step10-verification.md).

### Storage and access

Public PDFs live under `data/public/`. The three public artifacts in `indexes/public/` share the stem `pakistan_law_public` and have suffixes `.faiss`, `_chunks.pkl` and `_bm25.pkl`. Only load trusted index files. To rebuild these artifacts after changing the source PDFs, back up the existing indexes and run `python ingest_public.py` from the root with the Streamlit environment activated.

For private access, a trusted operator verifies membership and creates the first administrator locally. Substitute the actual username and firm ID in this example. The tool prompts for the password.

```powershell
.\.venv\Scripts\python.exe -m tools.manage_users create owner firm_alpha --role admin
```

There are no default demo accounts. An administrator can issue a single-use invitation for a user. Members can search their own firm and the combined corpus. Use the administrator upload panel to ingest PDFs. Firm documents and their indexes are stored separately under `data/firms/<firm_id>/` and `indexes/firms/<firm_id>/`. The upload path validates files and stages the updated index before publishing it locally.

## API

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | API health |
| `POST /auth/login`, `POST /auth/logout`, `GET /user/me` | Start, end or inspect a session |
| `POST /auth/invitations`, `POST /auth/signup` | Issue and accept invitations |
| `POST /search/public` | Public retrieval and optional cited answers |
| `POST /search/firm`, `POST /search/combined` | Authenticated local search |
| `POST /ingest/firm` | Administrator PDF upload |

Example public search request

```json
{
  "query": "What are the conditions for a valid contract under Pakistani law?",
  "top_k": 8,
  "expand": true,
  "include_answer": true,
  "answer_language": "auto"
}
```

Use `auto`, `en`, `ur` or `ur-Latn` for the answer language. Inspect `answer_status` before displaying an answer. Each citation's `source` is a one-based position in the returned `sources` array. Preserve source order. See the [response schemas](backend/models/schemas.py) for all fields.

## Verification

Run unit discovery in each environment. API integration tests also need `httpx` installed in the backend environment. UI tests need Streamlit. The public index checks require the public corpus and index files.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
.\backend\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe -m tests.verify_public_index
.\.venv\Scripts\python.exe evaluation.py --top-k 8 --no-generate --json-out tmp/retrieval.json
.\.venv\Scripts\python.exe -m tools.language_audit tmp/languages.json
npm.cmd --prefix frontend run build
```

See the [original retrieval baseline](reports/step3-baseline.md) and [multilingual verification](reports/step9-verification.md) for measurements and limitations.
