# Hiring desk

HR scores each interview answer. The desk can suggest an integer from 1 to 4 and a short reason. HR records the decision.

## Setup

Install Docker, Python 3.12, and Node 22.

```bash
python -m pip install -r backend/requirements.txt
npm install --prefix web
copy .env.example .env
```

Leave `GEMINI_API_KEY` empty unless a real worker should call Gemini. The model id is `GEMINI_MODEL`, default `gemini-3.5-flash-lite`.

Postgres from Compose is the database. On the host it is `127.0.0.1:5433`, user `hiring`, password `hiring`, database `hiring_desk`. Tests use `hiring_desk_test` on the same server.

## Run

```bash
docker compose up --build
```

Web: http://127.0.0.1:3000. API health: http://127.0.0.1:8000/health. Pages: `/` , `/interview` , `/hr`.

If `docker compose build` is intercepted locally, build with `docker buildx bake -f docker-compose.yml --load`, then `docker compose up -d --no-build`.

To load the September answer files onto the database the API is using:

```bash
set PYTHONPATH=backend
set DATABASE_URL=postgresql+psycopg://hiring:hiring@127.0.0.1:5433/hiring_desk
set AUDIO_DIR=audio-data
set PACK_ANSWERS_DIR=C:\Users\PC\Documents\business-systems-pack\answers
python -m app.seed_pack
```

That command does not call Gemini. Start the Compose worker only when a real key should score the queued text.

## Test

Postgres must already be listening on port 5433.

```bash
python -m pytest -q
npm test --prefix web
```

Pytest resets `hiring_desk_test` and does not call Gemini. Stop the worker before pytest if it is connected to that database, or it can claim rows the tests create.

## Architecture

### Data model

| Table | What it holds |
|---|---|
| `roles`, `questions` | Five role names and Q1–Q6. The guide is stored for HR only. |
| `candidates` | One role, a SHA-256 of the browser token, and an optional `pack_id` such as `C2041`. No name and no email. |
| `submissions` | One submit or resubmit, keyed by the SHA-256 of its idempotency key. |
| `answers` | Text or audio, a version, and `counts`. One counting row per candidate and question. Optional `pack_answer_id`. |
| `jobs` | Status `queued`, `scored`, `failed`, or `needs_a_person`. The suggestion is `score` and `reason` on this row. |
| `overrides` | HR scores. Append-only. The latest row is the one the board shows. |
| `hr_sessions` | SHA-256 of the mock HR cookie. No person and no password. |

### API

The browser calls Next.js at `/api/...`. Next.js forwards that to the API and keeps the cookies. The interview submit is drawn in [Interview submit request](.archify/sequence-web-request-20261104-185345/web-request.html).

![Interview submit request](docs/diagrams/interview-submit.png)

Candidate, no session required to read:

- `GET /roles`
- `GET /roles/{role_id}/questions` returns id, position, and prompt. The guide is omitted.
- `POST /interviews` creates the candidate when all six answers are present and sets cookie `hd_candidate`.
- `POST /interviews/resubmit` replaces the counting answers for that cookie.
- `GET /interviews/current` returns the receipt, or 401.

The receipt is `Your answer arrived.` plus the six prompts. It has no score, guide, or token.

HR, after `POST /hr/session` sets cookie `hd_hr`:

- `GET /hr/roles`
- `GET /hr/roles/{role_id}/board`
- `GET /hr/answers/{answer_id}/audio`
- `POST /hr/answers/{answer_id}/override` with a score from 1 to 4 and a reason
- `POST /hr/jobs/{job_id}/retry` for a current failed job

`GET /health` returns `{"status":"ok"}`.

### From an answer to a score

[From an answer to a score](.archify/dataflow-answer-to-score-20261104-185345/answer-to-score.html)

![From an answer to a score](docs/diagrams/answer-to-score.png)

A live submit writes six answers. Text starts as `queued`. Audio with no transcript starts as `needs_a_person` and is not sent to the model. `python -m app.seed_pack` writes the same tables for the pack files. A blank file is skipped. The later of two answers for one question counts.

The worker claims the oldest queued job with `FOR UPDATE SKIP LOCKED`, keeps the status `queued`, and commits a five-minute lease before the model call. Gemini sees the question, the guide, and the answer inside one untrusted block. A valid JSON object with an integer 1–4 and a reason becomes `scored`. Empty output, bad JSON, and a score outside 1–4 become `failed` with no score. If the answer tells the model what grade to give, the worker still calls the model once, then stores `needs_a_person` and no score. A transport failure or a missing key is retried up to five times, then `failed`.

HR sees the suggestion only when the job is `scored`. An override does not change the job. Retry queues the current failed answer again.

### Not in this app

Real accounts, email, and transcription. Names and emails from the pipeline log. Scores from `scoring_sheet.csv` and `hr_reference_scores.csv`. Automatic advance, reject, or a pass-mark average. A second HR scorer. Video. Sending audio bytes to the model. Inventing the questions a pack file does not contain.
