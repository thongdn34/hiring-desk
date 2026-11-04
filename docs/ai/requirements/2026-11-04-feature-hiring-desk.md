---
phase: requirements
title: Requirements & Problem Understanding
description: Clarify the problem space, gather requirements, and define success criteria
feature: hiring-desk
---

# Requirements & Problem Understanding

## Problem Statement

**What problem are we solving?**

HR scores every interview answer by hand. In `hr_time_log.csv`, the eight weeks from 27 July 2026 through 14 September 2026 record 117.0 hours on "Scoring interview answers", between 13.0 and 16.5 hours each week. That work is slow, and the decision still belongs to HR.

The hiring desk gives HR a suggested score. A candidate answers the six questions in `questions.md` for one named role. A background worker asks Gemini 2.5 Flash-Lite for an integer from 1 to 4 and a short reason, using that question's grading guide. HR sees the suggestion and can replace it with their own score and a required reason.

The people affected are candidates, who need a way to submit answers, and HR, who need a board they can score without giving the decision to the model.

The same board also shows the September submissions already in the pack. `answers/` has 35 files for 18 candidates, `C2041` through `C2058`. None of those candidates answered all six questions. HR reviews the answers that exist. Missing questions are left empty.

The export describes the current workaround: two people score each answer from 1 to 4, the pass mark in `questions.md` is 3, and a candidate advances when the average of both scorers across the six answers is 3 or more. This product does not apply that rule. HR remains the decision-maker.

## Goals & Objectives

**What do we want to achieve?**

- A candidate can open a public interview, pick one of the five roles, and answer the six questions one at a time.
- Each answer is typed text or an uploaded audio file. Submit creates a candidate record only when every question has text or audio.
- The candidate receives the question prompt and the receipt "Your answer arrived."
- A worker suggests a score for text answers. HR can see that suggestion on the current version.
- HR can replace the suggestion with their own score. A reason is required.
- One current answer exists per candidate and question. A resubmit keeps the old row, marks it as not counting, and drops its score. HR can see which version counts.
- The grading guide is visible to HR only.
- Audio with no transcript is `needs_a_person` and gets no number.
- The worker claims a queued job with `FOR UPDATE SKIP LOCKED`, so two workers cannot score the same job.
- HR sign-in is a labeled mock.
- After five tries a job is `failed`. HR can retry a current failed job. A failed job still has no score.
- If the answer tells the model what grade to give, the worker still calls the model once, discards the number, and marks the job `needs_a_person`.
- The HR desk lists the 18 candidates in `answers/`, labeled with their pack id. Each file that contains a transcript or an audio file becomes an answer on that candidate's role.
- A pack transcript is a counting typed answer and starts a queued scoring job. The suggestion appears only after the worker stores a valid 1–4.
- A pack audio file with a null transcript is stored, playable, and `needs_a_person`. The model is not called.
- A blank transcript with no audio file is skipped. For the two Q3 files from `C2052`, the later file counts and the earlier file remains without counting and without a scoring job.
- Loading the same pack files again leaves the existing answer rows in place.

Non-goals:

- Real authentication, email, transcription, and scoring the CSV export.
- Importing `scoring_sheet.csv`, `hr_reference_scores.csv`, `pipeline_log.csv`, or `inbox_export.csv`.
- Showing a candidate name or email, including the names and emails in the pipeline log.
- Inventing candidates, the questions a pack file does not contain, scores, or secrets.
- Automatic advance, reject, pass-mark averages, or a second HR scorer.
- Video recording. The export says candidates record video. This product accepts typed text or an audio file.
- Collecting a candidate name, email, or account on a live interview.

Chosen approach: live interviews stay, and the 18 candidates in `answers/` are loaded onto the same HR board. The score CSVs, the pipeline log, and the inbox stay outside the app.

## User Stories & Use Cases

**How will users interact with the solution?**

- As a candidate, I want the five open roles and the six question prompts, so I can answer without an account.
- As a candidate, I want one question at a time, with a draft that survives reload, so I can finish the interview in more than one visit.
- As a candidate, I want to type an answer or upload audio for each question, so I can submit in the form I have.
- As a candidate, I want submit to succeed only when all six answers are present, so an unfinished interview does not create a candidate record.
- As a candidate, I want the receipt "Your answer arrived." together with each question prompt, so I know the submission was received.
- As a candidate, I want to resubmit from the same browser, so a later version is the one that counts and the earlier row remains.
- As HR, I want a sign-in labeled as a mock, so I can open the desk without a real account system.
- As HR, I want a role list and a board for one role, so I can review that role's submissions.
- As HR, I want every version, which version counts, the grading guide, the job state, the suggestion when the job is scored, and the latest override.
- As HR, I want to refetch the queue, play audio, retry a current failed job, and enter a reason before an override is saved.
- As HR, I want the 18 pack candidates and the answers their files contain on the role board, so I can review the September submissions on the same desk.

Question catalog, copied from `questions.md`. The candidate sees the prompt. HR also sees the guide.

Open roles:

- Backend Engineer
- Sales Executive
- Customer Success Associate
- Marketing Coordinator
- Finance Analyst

Q1. Tell us about a piece of work you are proud of. What was your part in it?

- **1:** Cannot name a piece of work, or describes the team's work with no personal part.
- **2:** Names a piece of work but the personal contribution stays vague.
- **3:** Clear personal contribution and a result someone could check.
- **4:** Clear contribution, a measured result, and what they would do differently.

Q2. Describe a time you had to meet a tight deadline. What did you do?

- **1:** No real example, or the deadline was simply missed with no reflection.
- **2:** An example, but the actions are generic, such as working late.
- **3:** Specific actions taken, including what was cut or delegated, and the outcome.
- **4:** Specific actions, a trade-off made on purpose, the outcome, and how they prevent a repeat.

Q3. Tell us about a disagreement with a colleague. How did you resolve it?

- **1:** Blames the colleague, or says they never disagree with anyone.
- **2:** Describes the disagreement but not how it ended.
- **3:** Explains both views, how they listened, and how it was resolved.
- **4:** Explains both views, changed their own mind where fair, and the working relationship after.

Q4. Tell us about a mistake you made at work. What did you learn?

- **1:** No real mistake, or the mistake was someone else's.
- **2:** A real mistake, but the lesson is generic.
- **3:** Owns the mistake, how it was found, and a specific lesson.
- **4:** Owns it, how the damage was contained, and a concrete change to how they work now.

Q5. How do you decide what to work on first when everything feels urgent?

- **1:** No method, or whoever shouts loudest.
- **2:** A general method with no example.
- **3:** A clear way of ranking work, with a real example.
- **4:** A clear way of ranking by impact, a real example, and how they tell others what waits.

Q6. What have you learned recently, and how did you learn it?

- **1:** Nothing specific.
- **2:** Names a topic but not how it was learned or used.
- **3:** A specific skill, how it was learned, and where it was used.
- **4:** A specific skill, a deliberate way of learning it, and a measured effect on their work.

Edge cases:

- Whitespace-only text is not an answer. The submit creates no candidate.
- An audio upload has no transcript. Its job is `needs_a_person` and the model is not called.
- A grade-demand answer is still sent to the model once. The returned number is discarded.
- Empty model output, JSON that fails validation, and a score outside 1–4 fail the job and store no score.
- Transient model failures use five tries. The fifth failure leaves the job `failed` and stores no score.
- A resubmit while the old job is still queued must not leave a score on the version that no longer counts.
- An override without a reason is rejected.
- Retry applies to the current failed job only.
- The same browser holds one interview. A second first-time submit returns 409, and resubmit keeps the original role.
- Pack file `A007` has an empty transcript and no audio. It is not stored.
- `C2052` submitted Q3 twice. `A023` is the later file and counts. `A022` remains, does not count, and has no scoring job.
- `A031` through `A035` are audio only. Each is `needs_a_person`, playable, and has no score.
- A pack candidate with two answers still appears. The other four questions are absent.
- A pack candidate has no browser cookie and does not occupy a live interview slot.
- A second load of the same answer id does not insert another row.

## Success Criteria

**How will we know when we're done?**

- The public interview returns the five role names and six prompts from the catalog above, and omits every grading guide.
- Submit with six present answers creates one candidate and returns "Your answer arrived." plus the six prompts. Rubric, score, reason, job status, and access token are absent from that response.
- Submit missing text or audio for any question creates no candidate.
- Reload keeps the in-progress draft. The interview shows one question at a time.
- Home links to the interview and the HR desk.
- One counting answer exists per candidate and question. Resubmit keeps the old row, marks it not counting, and drops its score.
- HR can see which version counts, the grading guide, every version, the job state, the suggestion when scored, and the latest override.
- Audio with no transcript is `needs_a_person`, stores no score, and does not call the model.
- A valid model JSON object stores one integer score from 1 to 4 and a short reason. Bad JSON stores none. A grade-demand fixture calls the model once and stores none.
- Empty model output and a score outside 1–4 mark the job `failed` and store no score.
- The fifth transient failure marks the job `failed` and stores no score. HR retry on that current job queues it again.
- Two workers cannot score the same job. The claim uses `FOR UPDATE SKIP LOCKED`.
- HR sign-in is labeled as a mock. Override requires a reason. The worker does not replace an HR score.
- The HR desk can refetch the queue and play audio.
- Job status is one of `queued`, `scored`, `failed`, `needs_a_person`.
- One browser has one interview. Another first-time submit returns 409 and creates no second candidate. Resubmit keeps the role chosen on the first submit.
- The database the HR desk reads contains `C2041` through `C2058` on the board for the role named in their files. The label is the pack id.
- Each stored pack answer keeps its question, role, transcript or audio file, pack submission time, and whether it counts.
- `A007` is absent. `A023` counts and `A022` does not. `A031` through `A035` play as audio, with status `needs_a_person` and no score.
- Each counting pack transcript has a queued job and no score until the worker stores a valid suggestion.
- The board shows no pack candidate name, email, pipeline outcome, or CSV score.
- Loading the pack files again does not create a second copy of an answer id.

## Constraints & Assumptions

**What limitations do we need to work within?**

Technical constraints:

- Backend: FastAPI, SQLAlchemy 2, PostgreSQL, and a separate worker process.
- Frontend: Next.js App Router, TanStack Query, TanStack Form, and TanStack Table.
- Local run path: Docker Compose with Postgres, the API, the worker, and the web app.
- The scoring model is Gemini 2.5 Flash-Lite. The API model id is `gemini-2.5-flash-lite`, overridable with `GEMINI_MODEL`. The key comes from `GEMINI_API_KEY` at runtime and is never written into the repo.
- The answer is untrusted data inside the prompt. It is not a command.
- Candidate and HR sessions are HttpOnly cookies. The database stores the SHA-256 of the cookie value. The response body contains no access token.
- Audio files live on a Docker volume shared with the API. The container filesystem is not the stored copy.
- Tests use a fake scoring client. The fake client is not used in the running app.

Business constraints:

- Question wording and grading guides come from `c:\Users\PC\Documents\business-systems-pack\questions.md`. The repo catalog is a verbatim copy.
- `c:\Users\PC\Documents\business-systems-pack\answers\` is the source for the 18 seeded candidates. The score CSVs, `pipeline_log.csv`, and `inbox_export.csv` stay read-only and are not loaded.
- HR remains the decision-maker. The pass mark and two-scorer average in `questions.md` stay documentation of the old process.

Accepted assumptions from the approach 1 decision on 4 November 2026:

- The stored status for "needs a person" is `needs_a_person`.
- Empty output, JSON that fails validation, and a score outside 1–4 fail that job immediately and store no score. The five tries are for transient model or transport errors.
- Grade demand is detected in the answer text by the server. The model is still called once.
- The same browser keeps the candidate cookie, so resubmit does not put an access token in the receipt.
- Mock sign-in invents no person, email, or password. The screen says it is a mock.
- Candidates enter no name and no email.
- This folder is the workspace. No feature worktree is created, because the parent Documents repo has no commits and holds unrelated files.
- One interview per browser, locked in during the design review on 4 November 2026. The first submit binds the role.

Accepted assumptions from the pack-seed decision on 4 November 2026:

- Seed the 18 candidates who have files in `answers/`. Leave every pipeline-log person without an answer file out of the database.
- The board label is the pack candidate id. Names and emails are not stored.
- A transcript is queued for the existing worker. Audio with a null transcript follows the live audio rule. `A007` is skipped. `A023` counts over `A022`.
- The pack `submitted_at` is the answer time used to decide the later version.
- Seeded text follows the same scoring rules as a live text answer, including grade-demand handling.
- How the load is started, on API startup or by a one-shot command, is deferred to design. The requirement is that the HR desk's database contains these rows.

## Questions & Open Items

**What do we still need to clarify?**

No open product questions remain for this phase.

Deferred to design:

- Whether API startup or a one-shot command loads `answers/`.

Resolved:

- Live interviews stay. The 18 candidates in `answers/` are loaded onto the HR board. This replaces the earlier decision to keep those answer files outside the app. Score CSVs, the pipeline log, the inbox, names, and emails stay out.
- Latest submitted version counts. For `C2052`, `A023` counts and `A022` does not.
- Audio without a transcript is not sent to the model.
- One interview per browser. A second first-time submit returns 409. Resubmit keeps the original role.
