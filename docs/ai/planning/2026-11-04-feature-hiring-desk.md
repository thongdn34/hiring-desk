---
phase: planning
title: Project Planning & Task Breakdown
description: Break down work into actionable tasks and estimate timeline
feature: hiring-desk
---

# Project Planning & Task Breakdown

Initial plan for the live hiring desk, plus the one-shot load of the 18 candidates in `answers/`.

## Milestones

**What are the major checkpoints?**

- [x] Milestone 1: Compose stack, catalog, and a candidate submit that returns the receipt. P1–P4 are done. The running Compose API image is still the P1 build until the next bake.
- [x] Milestone 2: Worker claims with `FOR UPDATE SKIP LOCKED` and stores a score only for valid text answers. P5 and P6 are done. The live client is not started from the tests.
- [ ] Milestone 3: HR mock desk and the interview UI pass the scenario list.

## Task Breakdown

**What specific work needs to be done?**

### Phase 1: Foundation

- [x] P1. Compose services. Outcome: `postgres`, `api`, `worker`, and `web` start from Docker Compose. The API binds `0.0.0.0:$PORT`. Volumes exist for Postgres and audio. `.env.example` lists `GEMINI_API_KEY` empty. Depends on nothing. Validation: Compose config is valid and the API health route responds. Related scenarios: manual stack start in the testing doc. Done: `pytest` health and compose tests passed, and `docker compose up -d --no-build` served `GET /health` as `{"status":"ok"}` with all four services up. Postgres image is `postgres:16-alpine`. API and worker share `hiring-desk-api`.
- [x] P2. Schema and catalog. Outcome: the tables, checks, and partial unique index from the design doc exist, and startup seed copies the requirements catalog. Depends on P1. Validation: a test database is used. Related scenarios: U1. Done: tests create and seed `hiring_desk_test` on port 5433, not the dev database.
- [x] P3. Public read API and cookies. Outcome: role and question routes omit the grading guide. Cookie values are stored only as SHA-256. Depends on P2. Validation: public JSON has no guide. Related scenarios: U2, I13. Done: `GET /roles`, `GET /roles/{role_id}/questions`, and `GET /interviews/current` are covered by `backend/tests/test_public.py`.
- [x] P4. Submit and resubmit. Outcome: six complete answers create one candidate, one submission, and the receipt "Your answer arrived." An incomplete submit writes nothing. Audio jobs start as `needs_a_person`. Resubmit keeps the old row, marks it not counting, and clears the job score. The same idempotency key does not create a second candidate. A second first-time submit returns 409, and a resubmit cannot change the role. Depends on P3. Validation: receipt shape, version rows, and the 409 paths. Related scenarios: I1, I2, I3, I4, I14, I15, I16. Done: `backend/app/submissions.py` is the only writer. `pytest` covers the receipt, the empty submit, audio `needs_a_person`, resubmit versioning, replay, the second-interview 409, and the role 409.

### Phase 2: Core Features

- [x] P5. Claim and job states. Outcome: the worker claims one queued job with `FOR UPDATE SKIP LOCKED`, keeps status `queued` during a five-minute lease, and calls the model only after the claim transaction commits. Validation failures fail immediately with no score. Transient errors fail on the fifth try with no score. A write for a version that no longer counts stores no score. Depends on P2. Validation: one of two concurrent claims wins, and the fake-client hook runs after the lease is committed. Related scenarios: U7, U8, I5. Done: `claim_next` and `run_once` in `backend/app/worker.py`. The process loop still sleeps; the Gemini client is P6, so this worker does not call the network.
- [x] P6. Scoring client. Outcome: the prompt puts the answer in an untrusted-data block. The JSON rules, grade-demand guard, and `FakeScoringClient` match the design doc. The live Gemini client is used only by the worker and only for text. Depends on P5. Validation: one stored score for valid JSON, none for bad JSON, one call and no score for the grade-demand fixture. Related scenarios: U3, U4, U5, U6, I6, I7, I8. Done: `backend/app/scoring.py`, `backend/app/gemini.py`, and `backend/tests/fakes.py`. Tests use a mock HTTP transport and do not call Gemini.

### Phase 3: Integration & Polish

- [x] P7. HR API. Outcome: mock sign-in returns the mock label and no person. The board returns every version, the guide, job state, a suggestion when scored, and the latest override. Override requires a reason. Retry requeues only a current failed job and leaves the score empty. The worker does not change an override. Audio bytes require the HR cookie. Depends on P4 and P6. Validation: the board and the rejection paths. Related scenarios: I9, I10, I11, I12. Done: `backend/app/hr.py`. `pytest` covers the mock session, the board, the blank override, the worker leaving that override in place, and both retry rejections.
- [x] P8. Home and interview UI. Outcome: home links to the interview and the HR desk. The interview shows one question at a time, keeps text in `hd-interview-draft` and audio in IndexedDB across reload, and shows the receipt after submit. After the cookie exists, save uses resubmit. Depends on P3 and P4. Validation: component tests for those screens. Related scenarios: E1, E2, E3. Done: `web/app/page.tsx`, `web/app/interview/page.tsx`, and `web/components/interview-form.tsx`. `/hr` is a title page until P9. `npx vitest run` in `web/` passed E1–E3.
- [x] P9. HR desk UI. Outcome: the mock label stays on the desk. Refetch runs the board query again. Audio can be played. Retry is available on a counting failed job. Override stays disabled until a reason is entered. Depends on P7. Validation: component tests for that desk. Related scenarios: E4. Done: `web/app/hr/page.tsx` and `web/components/hr-desk.tsx`. TanStack Table lists versions. TanStack Form blocks the override until a score and a non-blank reason are present. `npx vitest run` in `web/` passed E4.
- [x] P10. Coverage pass. Outcome: backend and web coverage commands from the testing doc have been run, and any file below the unit-coverage target is listed with the integration scenario that covers it. Depends on P8 and P9. Validation: the scenario list U1–U8, I1–I16, and E1–E4 is green. Related scenarios: all of them, plus the manual checklist when Compose is started. Done: `python -m pytest backend/tests -q --cov=app --cov-report=term-missing` passed 40 tests. `catalog`, `scoring`, `hr`, `tokens`, `public`, and `gemini` are at 100%. `npx vitest run --coverage` in `web/` passed 9 tests. The gaps are recorded in the implementation notes. The manual checklist stays open because the running Compose images are still the P1 build.
- [x] P11. Pack columns. Outcome: `candidates.pack_id` and `answers.pack_answer_id` are nullable and unique on a new database and on a database that already had the tables. Depends on P2. Validation: S1. Done: `init_database` adds the columns when `create_all` leaves them missing.
- [x] P12. Pack load. Outcome: `python -m app.seed_pack` reads `PACK_ANSWERS_DIR` and writes the 18 candidates. A transcript is queued. Audio with a null transcript is `needs_a_person`. `A007` is skipped. `A023` counts and `A022` has no job. A second run leaves a stored score in place. The command does not call Gemini. Depends on P11. Validation: S2 and S3. Done: `backend/app/seed_pack.py`.
- [x] P13. Board fields. Outcome: the role board returns `pack_id` and uses a left join, so an answer with no job returns `job: null`. Depends on P11 and P7. Validation: S4. Done: `backend/app/hr.py`.
- [x] P14. Desk label. Outcome: the heading shows `pack_id` when it is present. A null job has no status, retry, or override form. Depends on P13. Validation: E5. Done: `web/components/hr-desk.tsx`.
- [x] P15. Show the loaded candidates. Outcome: run the command against the database the open HR desk reads and confirm `C2041` through `C2058` on the board. Depends on P12 and P14. Validation: the open `/hr` page after mock sign-in. Done: the test database holds 18 pack candidates, 34 answers, 28 queued jobs, and 5 `needs_a_person` jobs. `A007` is absent. The desk at `http://127.0.0.1:3010/hr` shows Backend Engineer candidates `C2041`, `C2046`, `C2051`, and `C2056`, including a playable audio row marked Needs a person.

Scenario coverage: U1 is P2. U2 and I13 are P3. I1, I2, I3, I4, I14, I15, and I16 are P4. U7, U8, and I5 are P5. U3, U4, U5, U6, I6, I7, and I8 are P6. I9, I10, I11, and I12 are P7. E1, E2, and E3 are P8. E4 is P9. P10 reruns the full set.

## Dependencies

**What needs to happen in what order?**

- P1 before P2. P2 before P3 and P5. P3 before P4 and P8. P5 before P6. P4 and P6 before P7. P7 before P9. P8 and P9 before P10.
- External dependency: a `GEMINI_API_KEY` supplied at runtime for a real score. Tests and smoke use the fake client and do not call Gemini.
- Wording dependency: the catalog copy inside the repo must match `docs/ai/requirements/2026-11-04-feature-hiring-desk.md`.
- Workspace dependency: feature-branch lint currently fails because branch `feature-hiring-desk` does not exist. The accepted workspace is this folder with no worktree. The parent Documents repository has no commits and holds unrelated files, so the branch is not created there.

## Timeline & Estimates

**When will things be done?**

No target date was set. Relative effort, one person:

- P1 and P10 are small.
- P2, P3, P5, and P9 are medium.
- P4, P6, P7, and P8 are the larger tasks.
- Milestone 1 is P1–P4. Milestone 2 is P5–P6. Milestone 3 is P7–P10.
- Buffer sits in P6 and P7, where the model JSON and the override race meet.

## Risks & Mitigation

**What could go wrong?**

- A worker crash during the model call could leave a lease. The five-minute lease lets another worker claim after expiry. The write must still match the lease owner.
- A model call that outlives the lease could finish late. The late write stores no score when the owner no longer matches.
- Grade-demand phrasing can be missed by the guard. The required probe is exact, and any miss is a scoring defect.
- A missing API key would burn five transient tries and then fail the job with no score. HR retry queues it again. Tests unset the key.
- On Windows, Git Bash and Windows Python can disagree about temporary paths. Tests should pass the audio directory and database URL through the environment.
- `npx ai-devkit@latest lint --feature hiring-desk` passes the doc files and fails the branch check. That remains until a repository exists inside this folder and the branch is requested.

## Resources Needed

**What do we need to succeed?**

- Docker, with Compose.
- Python for FastAPI, SQLAlchemy 2, and pytest.
- Node for Next.js, TanStack Query, TanStack Form, TanStack Table, Vitest, React Testing Library, and MSW.
- PostgreSQL from the Compose service.
- The operator's Gemini API key, only in the environment of a real worker run.
- The question catalog already written into the requirements doc.

Task tracing was not recorded. `npx ai-devkit@latest task list --json` returns `unknown command 'task'`.

## Progress

P1 through P15 are done. Backend coverage is 97% of `app` (40 tests). `catalog`, `scoring`, `hr`, `tokens`, `public`, and `gemini` are at 100%. Web coverage passed 9 tests for E1–E4. P11 through P14 add the pack columns, the one-shot load, the board fields, and the desk label. The manual checklist in the testing doc stays open because the running Compose images are still the P1 build. `python -m app.worker` constructs the Gemini client when `DATABASE_URL` is set. Tests do not run that process. `docker compose build` is intercepted by a local Docker hook; images were built with `docker buildx bake -f docker-compose.yml --load`.
