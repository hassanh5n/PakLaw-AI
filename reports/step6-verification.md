# Step 6 operational notes

## Account transition

Back up the existing user database, firm PDFs and indexes outside the checkout before updating another installation. Git no longer tracks data/users.sqlite3. Earlier commits still contain that file. Treat old passwords as exposed, rotate reused credentials and do not restore old accounts directly into active service. Keep the application database and both firm directories on persistent, access-controlled local storage.

The first startup marks legacy records inactive without deleting them. Old tokens expire at the transition. There are no automatic accounts or default credentials. A trusted operator verifies identity and membership independently, then runs the appropriate command from the project root. The commands prompt for a password without taking one on the command line. Use a new password of at least 12 characters and at most 72 UTF-8 bytes.

```powershell
python -m tools.manage_users create USERNAME FIRM_ID --role admin
python -m tools.manage_users reverify USERNAME FIRM_ID --role user
python -m tools.manage_users disable USERNAME
```

Create handles new usernames. Reverify handles inactive accounts and requires a different password. Both accept either admin or user. Disable revokes active sessions and outstanding invitations issued by the account. Firm IDs use 1–80 lowercase ASCII letters, digits, underscores or hyphens, beginning with a letter or digit. Verify the ID against the existing storage path. Review any legacy identifiers outside this format before migration.

An admin creates an invitation from the firm portal for a specific new username and shares the code privately. Acceptance grants ordinary membership only in the issuer's firm. The code expires in 24 hours, works once and is replaced if the same admin firm issues a new code for that name. The SQLite transaction consumes the invitation and creates the account together.

## Runtime

- Set PAKLAW_USERS_DB, PAKLAW_DATA_ROOT and PAKLAW_INDEX_ROOT consistently for all workers, the operator command and Streamlit. Use absolute paths. The index root must also contain the public index directory. Keep data and index directories outside any static file server.
- API sessions are opaque, revocable and backed by SQLite. Defaults are 60 minutes and a secure HTTP-only cookie. Configure PAKLAW_ACCESS_TOKEN_MINUTES and PAKLAW_COOKIE_SECURE as needed. For local HTTP only, set the latter to false. Restrict PAKLAW_FRONTEND_ORIGINS to trusted origins. The frontend keeps a bearer token in memory when cross-site cookies are unavailable. A refresh may require sign-in again. Deploy compatible frontend and backend versions together.
- Private and combined modes return source passages locally. They skip external expansion and generation. Public mode still supports Groq. Never enter confidential queries in public mode.
- Admins can upload PDF files up to 25 MiB and 1,000 pages with a usable text layer. A repeated name replaces the previous indexed passages at the same access level. Changing scope by replacement is rejected. Each frontend file is an independent request. A direct batch import validates the entire batch before publication.
- Per-firm SQLite locking serializes publication on one shared local filesystem. The revision marker refreshes reader caches. Failed builds leave published files unchanged. A failed file replacement rolls back earlier moves. Backups under each firm's .backups directory require the same protection as live data. Plan disk capacity and retention.
- If a worker stops mid-publication, .publishing blocks further access. Stop workers, preserve the affected directories, identify the revision recorded in the marker, and restore the previous index triplet, revision marker and corresponding PDFs from the matching backup or a verified snapshot. Validate counts and scope before clearing the marker and restarting. Do not serve a partially recovered vault.

## Verification

56 tests on Python 3.11 and 3.13 with the API dependencies and httpx. The API tests require FastAPI and httpx and otherwise skip. Tests include temporary SQLite stores, isolated paths, invitation and session expiry, concurrent writers, failed publication, stale caches, access levels and duplicate names. A separate offline TestClient run used the real embedding and reranking models with synthetic PDFs for two firms. Regular members saw only their own firm's permitted documents after replacement and in combined search. No live user records, firm documents or external generation were used for tests.

The Next.js production build and verification of 13,044 public passages passed. Step 6 reproduced all 90 ordered public result lists and relevance grades from Step 5 with expansion and generation off. Hybrid Hit@1 stayed 26/30 and Hit@8 stayed 30/30, versus 20/30 and 27/30 at Step 4. All 56 spans remained covered, up from 44 at Step 4. All three unrelated controls still returned no results. A single local run measured 996 ms median and 1,523 ms p95 versus 1,014 and 1,211 ms at Step 5. The slower tail warrants repeated runs before making performance claims.

## Render

The failed Step 5 build selected Python 3.14.3, which has no matching faiss-cpu 1.9.0 distribution. The repository now specifies Python 3.11 and uses the official PyTorch CPU wheel on Linux x86-64 CPython 3.11. Other platforms keep the original PyTorch pin. Both API import paths were checked locally. An existing explicit Render PYTHON_VERSION overrides the repository version file.

The current free Render service has ephemeral storage. Do not use it for persistent accounts, uploads or firm indexes. A successful build alone does not verify runtime memory, LFS assets, model availability or persistence.
