# SkillBridge

SkillBridge matches employees to open internal project roles. It turns each employee's skill profile
and each role's requirements into Sentence-BERT embeddings, then uses pgvector similarity search to
recommend the closest internal candidates.

CMSC 495 team project. Final release: [`v1.0.0`](https://github.com/ttsirinop/skillbridge/releases/tag/v1.0.0)
(Alpha for Unit 5: `v0.1.0-alpha`).

- **Using SkillBridge** (HR administrators and project managers): [docs/USER_MANUAL.md](docs/USER_MANUAL.md)
- **API reference:** `docs/openapi.json`, or the interactive page at `/docs` when the app is running
- **CI/CD pipeline and evidence** (screenshots, coverage, benchmark): [docs/CI_CD.md](docs/CI_CD.md)

## Team and contributions

| Team member | Role | Contributions |
|---|---|---|
| Thitti Sirinopwongsagon ([@ttsirinop](https://github.com/ttsirinop)) | Lead Architect | Repository structure, PostgreSQL + pgvector schema, GitHub Actions pipeline, README, PR template and review checklist; review follow-ups (PR #2); formal reviews of PR #1 and PR #5; releases `v0.1.0-alpha` and `v1.0.0`; CI/CD evidence (`docs/CI_CD.md`) |
| Jamari Smith ([@JSmith0910](https://github.com/JSmith0910)) | Interface Designer | Profile and role API, CSV import, OpenAPI spec and drift test, CODEOWNERS, AI matching engine and endpoint (PR #1); coverage gate, performance benchmark, and user manual (PR #5); formal review of the database layer and CI (issue #4); approval of PR #2; video plan and script |
| Camden Smith ([@CamdenSmithh](https://github.com/CamdenSmithh)) | Integration Lead | Formal peer review of PR #1 (code quality, security, performance, integration, documentation). The AI matching work planned for this role was covered by Thitti and Jamari for the Alpha. |

Earlier design work (pitch, backlog, architecture and UML, interface contracts) was split by the same
roles in Units 1 to 4.

## Architecture

```
Client ──HTTP──> FastAPI app (app/main.py)
                   ├── app/api/        profile, role, and CSV import endpoints
                   ├── app/matching/   Sentence-BERT embeddings + top-N ranking
                   └── app/db/         connections and schema setup
                                 │
                                 v
                   PostgreSQL 16 + pgvector (db/schema.sql)
```

Each module talks to the others only through function calls in its package, and only `app/db`
opens database connections. The engine works on the standardized skill-profile and role-profile
tables, never on raw resumes.

## Requirements

- Python 3.11 or newer
- Docker (for the local PostgreSQL + pgvector database)
- Git

## Install

```bash
git clone <repo-url>
cd skillbridge

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env               # then edit if needed
docker compose up -d db            # start PostgreSQL + pgvector
python -m app.db.connection        # create the tables and indexes
```

Install the AI model (Sentence-BERT). The CPU build of PyTorch keeps the download small:

```bash
pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-ai.txt
```

The first run downloads the `all-MiniLM-L6-v2` model (about 90 MB) and caches it.

## Usage

Start the API:

```bash
uvicorn app.main:app --reload
```

- Interactive API docs: http://localhost:8000/docs
- Liveness check: `GET /health`
- Database check: `GET /health/db`

Load the sample data and see the AI's top matches for three demo roles:

```bash
python -m scripts.seed_demo
```

### Endpoints

| Method and path | What it does |
|---|---|
| `POST /profiles` | Create an employee and skill profile (409 if the email exists) |
| `GET /profiles?limit=&offset=` | List profiles |
| `GET /profiles/{employee_id}` | Get one profile |
| `POST /profiles/import` | Upload a CSV of profiles; creates new ones, updates existing emails |
| `POST /roles` | Create a role profile with required skills |
| `GET /roles?status=open` | List roles, optionally by status |
| `GET /roles/{role_id}` | Get one role |
| `GET /roles/{role_id}/matches?limit=10` | **AI feature:** top internal candidates for the role, best first |

The full contract, with every field, type, and limit, is in `docs/openapi.json`. After changing an
endpoint or a model in `app/schemas.py`, run `python -m scripts.export_openapi` and commit the result;
CI fails if the code and the committed spec disagree.

### CSV import format

UTF-8, up to 1,000 rows and 1 MB. Columns: `full_name`, `email`, `skills` (required) and
`department`, `summary` (optional). Separate skills with semicolons. See `data/sample_profiles.csv`.

```csv
full_name,email,department,skills,summary
Avery Brooks,avery.brooks@example.com,Engineering,Python; FastAPI; PostgreSQL,Backend developer
```

Bad rows don't stop the import. The response lists each one with its line number and field:

```json
{"created": 49, "updated": 0, "errors": [{"row": 7, "field": "email", "message": "..."}]}
```

### How matching works

1. Each profile and role is turned into text (title, skills, summary) and embedded with Sentence-BERT.
2. `GET /roles/{id}/matches` ranks profiles by cosine similarity using pgvector's HNSW index.
3. Each result includes the score and the required skills the employee shares, so a manager can see
   why someone was recommended. Results are saved to `match_results` with the model version.

If the model is unavailable when a profile is saved, the profile is still stored, and its vector is
filled in the next time matching runs. If the model is unavailable at match time, the API returns
`503 {"detail": "AI model unavailable"}`.

## Running tests and lint

```bash
ruff check .
pytest -v
```

With coverage (CI requires at least 85% line coverage of `app/`):

```bash
pytest --cov
```

Tests marked `db` need a running database and `DATABASE_URL` set. Without it they're skipped locally.
GitHub Actions runs all of them on every push and pull request to `main` and `develop`, using a
pgvector service container.

The test suite uses `EMBEDDING_BACKEND=hashing`, a deterministic stand-in for the model, so most tests
run in seconds without PyTorch. A second CI job, `ai-model`, installs the real Sentence-BERT model and
runs the tests marked `ai` (`pytest -m ai`) on every push, so the AI feature itself is always tested.

## Quality metrics

| Metric | Result | Where it comes from |
|---|---|---|
| Automated tests | All pass in the main job (32 at this release), plus the real-model test in the `ai-model` job | `pytest -v` in CI |
| Test coverage | 92% of `app/` (statements and branches), minimum 85% enforced | `pytest --cov`; HTML report uploaded as the `coverage-report` CI artifact |
| Lint and security rules | 0 findings (style, bugbear, Bandit `S` rules) | `ruff check .` in CI |
| Contract drift | Code and `docs/openapi.json` checked for differences on every run | `tests/test_openapi.py` |
| Code reviews | Formal reviews on PR #1 and issue #4; PR #2 approved by the code owner | GitHub pull requests and issues |

### Performance benchmark

`python -m scripts.benchmark --yes` imports synthetic profiles (50, 500, and 2,000), then times 50 match
requests at each size. **It deletes all data in the configured database**, so run it against a
scratch database. The `ai-model` CI job runs it with the real Sentence-BERT model on every push and
posts the results to the job summary and the `benchmark` artifact.

Results with the real Sentence-BERT model (`sbert:all-MiniLM-L6-v2`, GitHub Actions runner, Python
3.11, 4 CPUs, PostgreSQL 16 + pgvector, in-process client, 50 match requests per size):

| Profiles | Import time | Import rate | Match p50 | Match p95 | Match max | Error rate |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 0.36 s | 139 rows/s | 13.9 ms | 16.2 ms | 18.4 ms | 0/54 (0.0%) |
| 500 | 2.90 s | 172 rows/s | 14.5 ms | 16.4 ms | 22.2 ms | 0/54 (0.0%) |
| 2,000 | 11.05 s | 181 rows/s | 18.9 ms | 20.4 ms | 156.2 ms | 0/55 (0.0%) |

The model loads in about 2.6 seconds on first use.

What the numbers show:

- **Matching scales well.** Going from 50 to 2,000 profiles (40 times the data) raises the median
  match time by 5 ms, because the HNSW index searches only a small part of the table. All 163 requests
  succeeded.
- **Import is the bottleneck.** About 180 profiles per second, almost all of it spent embedding
  profiles with the model. A full 1,000-row file takes about 5.5 seconds, which is acceptable for a
  batch upload but is why re-embedding should move to a background job before larger deployments.
- **One slow outlier.** The 156 ms maximum at 2,000 profiles was a single request, while p95 stayed at
  20 ms. It's most likely a database or garbage-collection pause, and worth watching in production.

## Branching and pull requests

- `main`: release-ready code only (tagged releases: `v0.1.0-alpha`, `v1.0.0`)
- `develop`: integration branch; all feature work merges here first
- `feature/<short-name>`: one branch per task, branched from `develop`

Every pull request needs a passing CI run and one teammate's approval. Use the PR template, and mark
any AI-generated code in it.

## Error handling

- If the database can't be reached, the API returns `503 {"detail": "Database unavailable"}` and
  logs the details on the server, without exposing connection info to the client.
- The schema enforces data rules: required fields, unique employee emails, length limits, allowed
  role statuses, and score ranges.
- Database writes run in a transaction that rolls back on any error, so a failed request doesn't
  leave partial data behind.

## Security considerations

- Configuration and credentials come from environment variables (`.env`, never committed). The
  credentials in `docker-compose.yml` and `.env.example` are for local development only.
- SQL uses parameterized queries only, never string formatting, to prevent SQL injection.
- `ruff` runs Bandit security rules (`S`) in CI.
- All input is validated before it reaches the database: email format, name and text lengths,
  at most 50 skills of 50 characters each, unknown fields rejected, and CSV uploads must be `.csv`
  files, capped at 1 MB and 1,000 rows by default (`MAX_UPLOAD_BYTES`, `MAX_IMPORT_ROWS`).
- Employee skill data is personal data. The Alpha uses sample data only; real deployments would need
  authentication, access control by role, and encryption in transit.
- Match results store the model version, so recommendations can be audited for bias and traced to
  the model that produced them.

## Known limitations and technical debt

- No authentication yet, so any client can read and write profiles.
- Embeddings are created on the request path. If the model changes, the first match request
  re-embeds every stale profile, which is fine for hundreds of rows but slow for tens of thousands.
  A background job should handle this before real deployment.
- `role_profiles.embedding` has no vector index yet; roles are looked up by id, so it isn't needed
  until roles are searched by similarity.
- ~~The CSV file limits are constants in code, not configuration.~~ Fixed after peer review: they are
  now `MAX_UPLOAD_BYTES` and `MAX_IMPORT_ROWS` environment variables (see `.env.example`).
