import logging
import os
import sys
import time
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db import open_session
from app.gemini import GeminiClient
from app.models import Answer, Job, Question
from app.scoring import ScoringResult, TransientError, build_prompt, demands_grade, interpret

log = logging.getLogger(__name__)

_BACKOFF = {
    1: timedelta(seconds=30),
    2: timedelta(minutes=1),
    3: timedelta(minutes=2),
    4: timedelta(minutes=4),
}


def claim_next(session: Session, owner: str):
    job = session.scalar(
        select(Job)
        .where(Job.status == "queued")
        .where(or_(Job.lease_expires_at.is_(None), Job.lease_expires_at < func.now()))
        .order_by(Job.created_at, Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        return None
    now = session.scalar(select(func.now()))
    job.lease_owner = owner
    job.lease_expires_at = now + timedelta(minutes=5)
    session.flush()
    return job.id


def _finish_without_score(job: Job) -> None:
    job.score = None
    job.reason = None
    job.raw_response = None
    job.lease_owner = None
    job.lease_expires_at = None


def _apply(session: Session, job_id, owner: str, outcome) -> None:
    row = session.execute(
        select(Job)
        .join(Answer, Answer.id == Job.answer_id)
        .where(
            Job.id == job_id,
            Job.status == "queued",
            Job.lease_owner == owner,
            Answer.counts.is_(True),
        )
        .with_for_update(of=Job)
    ).one_or_none()
    if row is None:
        return
    job = row[0]
    job.attempts += 1
    job.called_at = session.scalar(select(func.now()))
    kind = outcome.kind
    if kind == "transient":
        if job.attempts >= 5:
            job.status = "failed"
            _finish_without_score(job)
            return
        job.status = "queued"
        job.lease_expires_at = job.called_at + _BACKOFF[job.attempts]
        return
    if kind == "scored":
        job.status = "scored"
        job.score = outcome.score
        job.reason = outcome.reason
        job.raw_response = outcome.raw_response
        job.model = outcome.model
        job.lease_owner = None
        job.lease_expires_at = None
        return
    if kind == "needs_a_person":
        job.status = "needs_a_person"
        job.score = None
        job.reason = outcome.reason
        job.raw_response = outcome.raw_response
        job.model = outcome.model
        job.lease_owner = None
        job.lease_expires_at = None
        return
    job.status = "failed"
    _finish_without_score(job)


def run_once(session: Session, client) -> None:
    owner = str(uuid4())
    job_id = claim_next(session, owner)
    session.commit()
    if job_id is None:
        return
    model = getattr(client, "model_name", None)
    log.info("job %s request model=%s", job_id, model)
    loaded = session.execute(
        select(Answer.kind, Answer.body_text, Question.prompt, Question.guide)
        .join(Job, Job.answer_id == Answer.id)
        .join(Question, Question.id == Answer.question_id)
        .where(Job.id == job_id)
    ).one()
    if loaded.kind != "text" or not loaded.body_text:
        log.info("job %s skipped kind=%s", job_id, loaded.kind)
        return
    request = build_prompt(loaded.prompt, loaded.guide, loaded.body_text)
    try:
        raw = client.complete(request)
    except TransientError as exc:
        outcome = ScoringResult(kind="transient")
        log.info("job %s transient error=%s", job_id, exc)
    else:
        if demands_grade(loaded.body_text):
            outcome = ScoringResult(kind="needs_a_person", model=model)
        else:
            outcome = interpret(raw)
            if outcome.kind in {"scored", "needs_a_person"}:
                outcome.model = model
        log.info("job %s %s score=%s", job_id, outcome.kind, outcome.score)
    _apply(session, job_id, owner, outcome)
    session.commit()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(message)s",
        stream=sys.stderr,
        force=True,
    )
    client = GeminiClient()
    while True:
        if os.environ.get("DATABASE_URL"):
            with open_session() as session:
                run_once(session, client)
        time.sleep(2)


if __name__ == "__main__":
    main()
