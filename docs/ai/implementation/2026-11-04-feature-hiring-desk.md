---
phase: implementation
title: Implementation Guide
description: Technical implementation notes, patterns, and code guidelines
feature: hiring-desk
---

# Implementation Guide

## Development Setup

**How do we get started?**

- Python 3.12, Node 22, and Docker Compose.
- Install API test dependencies with `python -m pip install -r backend/requirements.txt`.
- Web dependencies are installed in the image from `web/package-lock.json`. For local UI work, run `npm install` in `web/`.
- Copy `.env.example` to `.env` only when a real `GEMINI_API_KEY` is needed. Tests and the current stack leave that value empty.
- `docker compose build` is intercepted by a local Docker hook. Build with `docker buildx bake -f docker-compose.yml --load`, then `docker compose up -d --no-build`.
- API health: `http://127.0.0.1:8000/health`. Web: `http://127.0.0.1:3000`. Postgres on the host: port `5433`.

## Code Structure

**How is the code organized?**

- `backend/app/main.py` is the FastAPI app. `GET /health` returns `{"status": "ok"}`. When `DATABASE_URL` is set, startup calls `init_database`.
- `backend/app/catalog.py` holds the five roles and Q1–Q6 prompts and guides.
- `backend/app/models.py` is the SQLAlchemy 2 schema. `backend/app/db.py` creates tables, adds missing pack columns, and upserts the catalog. `open_session` reads `DATABASE_URL`.
- `backend/app/seed_pack.py` is `python -m app.seed_pack`. The API process and the worker do not import it.
- `backend/app/public.py` serves `GET /roles`, `GET /roles/{role_id}/questions`, and `GET /interviews/current`. A public question is id, position, and prompt.
- `backend/app/submissions.py` owns `record_submission`, `POST /interviews`, and `POST /interviews/resubmit`.
- `backend/app/hr.py` owns the mock HR session, the role board, answer audio, override, and retry.
- `backend/app/tokens.py` hashes the `hd_candidate` cookie with SHA-256 before it is compared or stored.
- `backend/app/scoring.py` builds the prompt, checks the grade-demand expression, and interprets model JSON.
- `backend/app/gemini.py` is the live Gemini client. Only `python -m app.worker` constructs it.
- `backend/tests/fakes.py` holds `FakeScoringClient`. Application code does not import it.
- `backend/app/worker.py` claims one queued job, commits the lease, then applies one scoring result.
- `backend/tests` holds pytest. `pytest.ini` puts `backend` on the Python path.
- `docker-compose.yml` runs `postgres`, `api`, `worker`, and `web`. API and worker use the image `hiring-desk-api`.
- `web` is a Next.js App Router app. `web/app/page.tsx` links to `/interview` and `/hr`. `web/app/interview/page.tsx` renders the interview form. `web/app/hr/page.tsx` renders the HR desk. `web/components/interview-form.tsx` uses TanStack Query and TanStack Form. `web/components/hr-desk.tsx` uses TanStack Query, TanStack Form, and TanStack Table. Draft text is `web/lib/draft.ts`. Audio blobs are `web/lib/audio-draft.ts`.

## Implementation Notes

**Key technical details to remember:**

### Core Features

- P11 and P12 are in place. `ensure_pack_columns` adds nullable unique indexes `uq_candidates_pack_id` and `uq_answers_pack_answer_id` after `create_all`, including when the tables already exist. `seed_pack` sorts files by candidate and `submitted_at`, skips a blank transcript with no audio, and stores one candidate per pack id with a discarded random token hash. A transcript gets a `queued` job. An audio file with a null transcript is copied to `{answer_id}.m4a` with content type `audio/mp4` and a `needs_a_person` job. The later answer for a question counts. An earlier answer in that same load is left without a job when it has no score yet. A second run finds `pack_answer_id` and does not change that row. `main` exits when `PACK_ANSWERS_DIR` is empty or not a directory, before it opens the database. `.env.example` lists `PACK_ANSWERS_DIR` empty.
- P13 and P14 are in place. The board payload includes `pack_id` and left-joins jobs. `job` is null when the answer has no job. The desk heading uses `pack_id` when it is present. A null job renders no status, retry, or override form.
- P15 loaded `c:\Users\PC\Documents\business-systems-pack\answers` into `hiring_desk_test` with `python -m app.seed_pack`. The command did not start the worker and did not call Gemini. The local API on port 8010 and Next on port 3010 serve that database. After mock sign-in, Backend Engineer shows `C2041`, `C2046`, `C2051`, and `C2056`. `C2056` Q2 plays as audio and is Needs a person.
- P1 is in place: Compose, health, and an empty Gemini key in `.env.example`.
- P2 is in place: startup seed copies the catalog. The partial unique index is `uq_answers_one_counting`. Score checks are `ck_jobs_score` and `ck_overrides_score`. Guide text is stored as numbered lines. Tests reset the `public` schema in `hiring_desk_test` before seeding, because that database had leftover tables from an earlier schema.
- P3 is in place: public role and question JSON omits the grading guide. `GET /interviews/current` returns the receipt and prompts, or 401 when the cookie is missing. A missing role returns 404.
- P4 is in place. `record_submission` is the only writer for a live interview. `seed_pack` is the other writer, and it does not issue a cookie. Text jobs start `queued`. Audio jobs start `needs_a_person` with a null score and `attempts` 0. The upload is `{answer_id}.upload` under `AUDIO_DIR`, written before commit and deleted if the transaction rolls back. Replay of a known idempotency hash returns that receipt and is checked before the 409. A valid cookie plus a new key returns `This browser already has an interview. Submit again to replace the answers.` Resubmit with another role returns `This interview stays on the original role.` and writes nothing. Resubmit marks the old row not counting, clears score, reason, and raw response, and turns a still-queued job into `failed` / `superseded`. The new counting row is inserted only after that update is flushed, so `uq_answers_one_counting` holds. The success cookie is HttpOnly, `SameSite=Lax`, `Path=/`, and `Secure` only when the request is HTTPS. `python-multipart==0.0.20` parses the form.
- The API command is `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
- Postgres is `postgres:16-alpine`, published on host port `5433`. That image was already present locally.
- The worker command is `python -m app.worker`. Each pass calls `run_once` when `DATABASE_URL` is set, then sleeps two seconds. The client is `GeminiClient`. A missing `GEMINI_API_KEY`, a timeout, a connection error, or HTTP 408, 429, or 5xx raises `TransientError` and uses the five-try path. Tests call `run_once` with `FakeScoringClient` and do not start this process.
- P7 is in place. `POST /hr/session` ignores any submitted person, email, or password and returns `{ "mock": true, "label": "Mock sign-in" }`. The `hd_hr` cookie is HttpOnly, `SameSite=Lax`, `Path=/`, and `Secure` only on HTTPS. The database stores its SHA-256. The board lists candidates by id and `created_at`, then every answer version with the prompt, guide, `counts`, kind, text or audio URL, job state, a suggestion only when status is `scored` and a score is present, and the latest override. It does not include `raw_response`. Override appends a row and does not change the job. A blank reason is rejected. Retry is allowed only when the job is `failed` and the answer counts; it sets `queued`, zeroes attempts, and clears the error, lease, score, reason, and raw response. Anything else returns 409 with `Only a current failed answer can be retried.` Audio bytes are served only to an HR session, and the file path must stay inside `AUDIO_DIR`.
- P6 is in place. The user message puts the question and the grading guide before one `<<<UNTRUSTED>>>` block. The answer text is the only text inside that block, and a copy of the closing marker inside the answer is neutralized. Grade demand is the case-insensitive expression from the design doc, with `.` matching newlines. A match still calls the client once and then stores `needs_a_person` with null score, reason, and raw response. Other JSON is interpreted by `interpret`: score 1–4 with a non-empty reason and `needs_a_person: false` becomes `scored`; `needs_a_person: true` keeps the reason and stores no score; empty text, bad JSON, a non-integer, a score outside 1–4, or a blank reason becomes `failed` with no score. The model id sent to Gemini is `GEMINI_MODEL`, or `gemini-2.5-flash-lite` when that variable is empty. The key is sent as the `x-goog-api-key` header.
- P5 is in place. `claim_next` locks the oldest queued job whose lease is empty or expired with `FOR UPDATE SKIP LOCKED`, sets a five-minute lease, and leaves status `queued`. `run_once` commits that lease before `client.complete(request)`. The later write requires the answer to count, the job to still be `queued`, and the lease owner to match. A transient result sets the backoff lease to 30 seconds, 1 minute, 2 minutes, or 4 minutes and increments `attempts`. Attempt 5 sets `failed`, stores no score, and clears the lease. A `failed` result does that on the first response. A `scored` result stores the score, reason, raw response, and model. A result for `counts` false leaves attempts at the value from before that call.
- P10 coverage, from `python -m pytest backend/tests -q --cov=app --cov-report=term-missing` (40 passed, 97% of `app`) and `npx vitest run --coverage` in `web/` (9 passed). `catalog.py`, `scoring.py`, `tokens.py`, `hr.py`, `public.py`, `gemini.py`, `models.py`, and `main.py` are at 100%. `pytest-cov==6.0.0` is in `backend/requirements.txt`. The web command includes `app`, `components`, and `lib`. The v8 report lists each of those files a second time at 0%; the executed copy is the row with a percentage. Gaps below 100%: `db.py` line 17 raises if a catalog guide is not a list, and U1 seeds the real list guides. `worker.py` lines 127–132 and 136 are `main()`, the process loop. Tests call `run_once` (U7, U8, I5, I6) and do not start that loop, because it constructs `GeminiClient`. `submissions.py` is 93%. The missed lines are a disallowed audio extension (60), an allowed audio content type (63), an oversized request (69), a blank role or idempotency key (74, 76), a missing question field (81), an oversized audio file (87), a counting answer with no job during resubmit (127), deleting a file after a failed write (208), an unknown role (218), a resubmit cookie that matches no candidate (269), and a resubmit key that belongs to another candidate (278). I1, I2, I4, I15, and I16 cover the neighboring submit and resubmit paths. On the web, `app/page.tsx` and the executed `app/hr/page.tsx` are at 100% (E1, E4). `app/interview/page.tsx` and `app/layout.tsx` are not imported by the component tests; E2 and E3 render `InterviewForm`. `hr-desk.tsx` statements are 100% and branches 89%; the missed branches are a failed role or board fetch, a failed sign-in, and a retry response that is not ok (E4 covers the success path). `interview-form.tsx` lines are 96%; the missed lines are a failed audio-draft read and the Back button (E2 covers reload and Next). `audio-draft.ts` is 70%; the missed lines are a failed transaction and a thrown `put` (E2 covers a successful restore, and the quota test rejects `saveAudio` before that `put`). `draft.ts` is 90%; the missed lines are invalid JSON (E2 restores a valid draft).
- P9 is in place. The desk always shows "Mock sign-in". Sign in posts `/api/hr/session` with `credentials: "include"`, then TanStack Query loads `/api/hr/roles` and the selected role's `/api/hr/roles/{roleId}/board`. Refetch calls that board query again. TanStack Table renders every answer version with the prompt, guide, counts, text or audio, job status, `last_error` when present, suggestion, and latest override. An audio URL from the API is prefixed with `/api` so the Next rewrite can reach it, and the element has `controls`. Retry is a button only when the answer counts and the job is `failed`; it posts `/api/hr/jobs/{id}/retry`. The override form is TanStack Form and is shown for a counting answer. Save stays disabled until the score is 1–4 and the reason is non-blank after trim. Save posts JSON `{ score, reason }` to `/api/hr/answers/{id}/override`. A non-counting answer has no retry and no override form. `npx vitest run` in `web/` passed 9 tests.
- P8 is in place. Home links are Interview (`/interview`) and HR desk (`/hr`). The interview shows one prompt. The role select is React state so the questions query runs. Text is stored in `localStorage` key `hd-interview-draft` as `{ roleId, index, texts }` with six strings. Audio is stored in IndexedDB database `hd-interview`, object store `audio`, keyed by question id. Each audio transaction closes its connection. A quota failure keeps the file in memory and shows `This browser cannot store the audio. It will stay on this page until you leave.` Next and Back write the draft in the click handler. Submit posts `FormData` to `/api/interviews` with `credentials: "include"` and a 64-character hex idempotency key. After `GET /interviews/current` returns 200, or after a successful submit, the role select is disabled and the next save posts `/api/interviews/resubmit`. The receipt view shows the returned sentence and prompts, and Edit answers returns to the form. The receipt does not show the typed answers. The interview page loads the form with `ssr: false` because the draft is read from `localStorage` during render. `web/package.json` has `"type": "module"`. Vitest is 3.2.4 with `globals: true`. `npx vitest run` in `web/` passed 5 tests.

### Patterns & Best Practices

- Tests unset `GEMINI_API_KEY` and point `AUDIO_DIR` at a temporary directory in `backend/tests/conftest.py` before the app is imported.
- Runtime and test dependencies currently share `backend/requirements.txt`, including pytest. Split them when the image is next rebuilt if the image should stay smaller.

## Integration Points

**How do pieces connect?**

- Compose network: API uses `postgres:5432`. The host uses `127.0.0.1:5433`.
- Web `API_URL` is `http://api:8000` in Compose. `web/next.config.ts` rewrites `/api/:path*` to `${API_URL ?? "http://127.0.0.1:8000"}/:path*`. The web Dockerfile sets `ENV API_URL=http://api:8000` before `npm run build`, because Next bakes rewrites at build time. The browser calls `/api/...` with `credentials: "include"` and does not set `Content-Type` on `FormData`.
- The API process does not import the Gemini client. Tests call `FakeScoringClient` or a mock HTTP transport. A real Gemini request happens only when `python -m app.worker` runs with `DATABASE_URL` and `GEMINI_API_KEY` set.

## Error Handling

**How do we handle failures?**

- Health has no dependency on the database, so the API can answer before Postgres is ready.
- A scoring result is stored only when the claimed answer still counts and the lease owner still matches. A crash during the client call leaves the five-minute lease in place. A missing key or a transport failure is a transient try, not a stored score. The running Compose image is still the P1 build, so that container does not score yet.

## Performance Considerations

**How do we keep it fast?**

- One local Compose project. No pool or cache beyond the Postgres data volume.

## Security Notes

**What security measures are in place?**

- `.env.example` contains `GEMINI_API_KEY=` with an empty value. The compose test rejects a filled example line of that form only by requiring the empty assignment.
- The local Postgres password is the development value `hiring` inside Compose. It is not a Gemini credential.
- Health returns only `{"status": "ok"}`.
