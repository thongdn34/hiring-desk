# Hiring desk

## Overview

The hiring desk is a Python and TypeScript application. A candidate answers six questions for one role. A worker asks Gemini for a suggested score from 1 to 4. HR sees that suggestion and can record a different score with a required reason.

Language and runtime: Python 3.12 (FastAPI, SQLAlchemy 2, PostgreSQL) and Node 22 (Next.js App Router). The supported run path is Docker Compose: `postgres`, `api`, `worker`, and `web`.

Entry points:

- `backend/app/main.py` is the API.
- `python -m app.worker` is the scoring process.
- `python -m app.seed_pack` loads answer files. The API does not call it.
- `web/app/page.tsx`, `web/app/interview/page.tsx`, and `web/app/hr/page.tsx` are the pages.

## Implementation Details

### Catalog and sessions

`init_database` creates tables, adds `pack_id` and `pack_answer_id` when an older database lacks them, and upserts the five roles and Q1–Q6 from `catalog.py`. Guides are stored as numbered lines. Public question JSON omits them.

Candidate and HR cookies are HttpOnly. The database stores SHA-256 hex only (`tokens.hash_token`). The response body has no access token.

### Live interview

`record_submission` is the only writer for a browser interview. The first submit needs all six answers, creates one candidate, and binds the role. A second first-time submit from that cookie returns 409. Resubmit keeps the role, marks the old rows as not counting, and clears any score on those jobs. A still-queued old job becomes `failed` with `last_error` `superseded`.

Text jobs start `queued`. Audio jobs start `needs_a_person` with a null score. The upload is written under `AUDIO_DIR` before the transaction commits and removed if the transaction rolls back.

The interview page shows one question at a time. Text drafts live in `localStorage` key `hd-interview-draft`. Audio drafts live in IndexedDB database `hd-interview`. The form is loaded with server rendering off because the draft reads `localStorage`.

### Pack load

`seed_pack` reads `PACK_ANSWERS_DIR`. It refuses to run when that directory is missing, and it does this before opening the database. Each file with a transcript or an audio file becomes an answer labeled with the pack ids. A blank transcript with no audio is skipped. The later file for the same candidate and question counts. An earlier file in that load has no job when it has no score yet. A second run leaves an existing `pack_answer_id` in place, including a score already stored. Pack candidates get a random token hash that is never issued as a cookie.

### Worker

`claim_next` locks the oldest `queued` job whose lease is empty or expired, using `FOR UPDATE SKIP LOCKED`. It sets a five-minute lease and leaves the status `queued`. `run_once` commits that lease, then calls `client.complete`. A non-text row is returned before the call. The result is stored only when the answer still counts, the job is still `queued`, and the lease owner matches.

`scoring.py` builds the prompt, detects a grade demand, and interprets JSON. `gemini.py` is constructed only by `worker.main`. Tests pass `FakeScoringClient` or a mock HTTP transport into `run_once`.

### HR desk

`POST /hr/session` ignores any submitted person, email, or password and returns `{ "mock": true, "label": "Mock sign-in" }`. The board lists every version, the guide, the job, a suggestion only when status is `scored` and a score is present, and the latest override. `raw_response` is not returned. The heading shows `pack_id` when it is present. An answer with no job has no status, retry, or override form.

## Dependencies

Imports, followed to depth 3. External packages are listed once.

```mermaid
graph TD
  web[Next.js pages]
  main[app.main]
  public[app.public]
  submissions[app.submissions]
  hr[app.hr]
  worker[app.worker]
  seed[app.seed_pack]
  db[app.db]
  models[app.models]
  catalog[app.catalog]
  tokens[app.tokens]
  scoring[app.scoring]
  gemini[app.gemini]

  web -->|rewrite /api| main
  main --> public
  main --> submissions
  main --> hr
  main --> db
  public --> db
  public --> catalog
  public --> models
  public --> tokens
  submissions --> db
  submissions --> models
  submissions --> tokens
  hr --> db
  hr --> catalog
  hr --> models
  hr --> tokens
  db --> catalog
  db --> models
  worker --> db
  worker --> models
  worker --> scoring
  worker --> gemini
  gemini --> scoring
  seed --> db
  seed --> models
  seed --> catalog
  seed --> tokens
```

- Imports: FastAPI routers, SQLAlchemy models, the catalog, and `hash_token`.
- Calls: `init_database`, `record_submission`, `claim_next`, `run_once`, `build_prompt`, `interpret`, `demands_grade`, `seed_pack`.
- Services: PostgreSQL, the audio volume, and Gemini only from the worker process.
- External packages: `fastapi`, `uvicorn`, `sqlalchemy`, `psycopg`, `httpx`, `python-multipart`, `next`, `react`, `@tanstack/react-query`, `@tanstack/react-form`, `@tanstack/react-table`.

## Visual Diagrams

```mermaid
stateDiagram-v2
  [*] --> queued: text answer
  [*] --> needs_a_person: audio file
  queued --> scored: valid score JSON
  queued --> needs_a_person: grade demand or model flag
  queued --> failed: bad output or fifth transient error
  failed --> queued: HR retry on a counting answer
```

An override is a separate row. It does not change the job status.

## Additional Insights

- The suggestion lives on `jobs`. A second suggestion table would let a null score exist in two places.
- `create_all` does not alter an existing table. `ensure_pack_columns` adds the two pack columns and their unique indexes.
- Grade demand still spends one model call, then discards the number.
- Tests unset `GEMINI_API_KEY` before importing the app. Starting `python -m app.worker` with a key set will score whatever is queued.
- The September score CSVs, pipeline log, and inbox are not loaded. Pack people are synthetic, and the desk stores the pack id rather than a name or email.

## Metadata

- Date: 2026-11-04
- Depth: application entry points, dependencies to depth 3
- Files read: `backend/app/main.py`, `public.py`, `submissions.py`, `hr.py`, `worker.py`, `scoring.py`, `gemini.py`, `seed_pack.py`, `db.py`, `models.py`, `catalog.py`, `tokens.py`, `docker-compose.yml`, `.env.example`, `web/next.config.ts`, `web/package.json`, `pytest.ini`

## Next Steps

- Rebuild the Compose images when the running containers are older than this source. `docker compose build` may need `docker buildx bake -f docker-compose.yml --load` on this machine.
- Run `python -m app.seed_pack` against the database the desk is reading when the September candidates should appear.
- Leave the worker stopped during pytest.
