import json
import threading
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.db import init_database
from app.models import Answer, Candidate, Job, Submission
from app.scoring import TransientError
from app.tokens import hash_token
from app.worker import claim_next, run_once
from fakes import FakeScoringClient
from test_submit import TEST_URL, reset_database


def prepare(monkeypatch):
    engine = reset_database(monkeypatch)
    init_database(TEST_URL)
    return engine


def add_queued_job(
    engine, *, counts: bool = True, body: str = "I shipped the billing export and checked the totals."
) -> tuple[object, object]:
    with Session(engine) as session:
        candidate = Candidate(role_id="backend-engineer", token_hash=hash_token(str(uuid4())))
        session.add(candidate)
        session.flush()
        submission = Submission(
            candidate_id=candidate.id,
            idempotency_hash=hash_token(str(uuid4())),
        )
        session.add(submission)
        session.flush()
        answer = Answer(
            submission_id=submission.id,
            candidate_id=candidate.id,
            question_id="Q1",
            version=1,
            kind="text",
            body_text=body,
            counts=counts,
        )
        session.add(answer)
        session.flush()
        job = Job(answer_id=answer.id, status="queued", attempts=0)
        session.add(job)
        session.commit()
        return job.id, answer.id


def job_row(engine, job_id):
    with engine.connect() as connection:
        return connection.execute(
            text(
                "SELECT status, attempts, score, reason, raw_response, lease_owner, "
                "EXTRACT(EPOCH FROM (lease_expires_at - now())) AS delay "
                "FROM jobs WHERE id = :id"
            ),
            {"id": job_id},
        ).one()


def expire_lease(engine, job_id) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE jobs SET lease_expires_at = now() - interval '1 second' WHERE id = :id"
            ),
            {"id": job_id},
        )


def result(kind: str, **extra):
    payload = {"score": None, "reason": None, "raw_response": None, "model": None}
    payload.update(extra)
    return SimpleNamespace(kind=kind, **payload)


class ScriptedClient:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    def complete(self, request: str) -> str:
        self.calls += 1
        assert "billing export" in request
        item = self.results.pop(0)
        if item.kind == "transient":
            raise TransientError("scripted")
        if item.kind == "failed":
            return "not-json"
        return json.dumps(
            {"score": item.score, "reason": item.reason, "needs_a_person": False}
        )


def test_transient_errors_fail_on_the_fifth_try_and_validation_fails_immediately(monkeypatch):
    engine = prepare(monkeypatch)
    job_id, _answer_id = add_queued_job(engine)
    transient = ScriptedClient([result("transient")])
    with Session(engine) as session:
        run_once(session, transient)
    first = job_row(engine, job_id)
    assert transient.calls == 1
    assert first.status == "queued"
    assert first.attempts == 1
    assert first.score is None
    assert 20 <= first.delay <= 40

    with Session(engine) as session:
        run_once(session, ScriptedClient([result("transient")]))
    assert job_row(engine, job_id).attempts == 1

    delays = {2: (50, 70), 3: (110, 130), 4: (230, 250)}
    for attempt, (low, high) in delays.items():
        expire_lease(engine, job_id)
        with Session(engine) as session:
            run_once(session, ScriptedClient([result("transient")]))
        row = job_row(engine, job_id)
        assert row.status == "queued"
        assert row.attempts == attempt
        assert row.score is None
        assert low <= row.delay <= high

    expire_lease(engine, job_id)
    with Session(engine) as session:
        run_once(session, ScriptedClient([result("transient")]))
    finished = job_row(engine, job_id)
    assert finished.status == "failed"
    assert finished.attempts == 5
    assert finished.score is None
    assert finished.lease_owner is None
    assert finished.delay is None

    invalid_id, _answer = add_queued_job(engine)
    invalid = ScriptedClient([result("failed")])
    with Session(engine) as session:
        run_once(session, invalid)
    expire_lease(engine, invalid_id)
    with Session(engine) as session:
        run_once(session, invalid)
    row = job_row(engine, invalid_id)
    assert invalid.calls == 1
    assert row.status == "failed"
    assert row.attempts == 1
    assert row.score is None
    assert row.reason is None
    assert row.raw_response is None


def test_a_result_for_an_answer_that_no_longer_counts_stores_no_score(monkeypatch):
    engine = prepare(monkeypatch)
    job_id, answer_id = add_queued_job(engine)

    class DropCounts:
        def __init__(self):
            self.calls = 0

        def complete(self, _request: str) -> str:
            self.calls += 1
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE answers SET counts = false WHERE id = :id"),
                    {"id": answer_id},
                )
            return json.dumps(
                {"score": 4, "reason": "Clear measured result.", "needs_a_person": False}
            )

    client = DropCounts()
    with Session(engine) as session:
        run_once(session, client)
    row = job_row(engine, job_id)
    assert client.calls == 1
    assert row.score is None
    assert row.reason is None
    assert row.raw_response is None
    assert row.status == "queued"
    assert row.attempts == 0


def test_one_of_two_concurrent_claims_wins(monkeypatch):
    engine = prepare(monkeypatch)
    job_id, _answer_id = add_queued_job(engine)
    first = Session(engine)
    second = Session(engine)
    second.execute(text("SET lock_timeout = '1s'"))
    try:
        claimed = claim_next(first, "worker-a")
        skipped = claim_next(second, "worker-b")
        assert claimed == job_id
        assert skipped is None
        first.commit()
    finally:
        first.close()
        second.close()
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE jobs SET lease_owner = NULL, lease_expires_at = NULL WHERE id = :id"
            ),
            {"id": job_id},
        )

    started = threading.Event()
    release = threading.Event()

    class BlockingClient:
        def __init__(self):
            self.calls = 0

        def complete(self, request: str) -> str:
            self.calls += 1
            assert "billing export" in request
            with engine.connect() as connection:
                visible = connection.execute(
                    text(
                        "SELECT status, score, lease_owner, "
                        "EXTRACT(EPOCH FROM (lease_expires_at - now())) AS delay "
                        "FROM jobs WHERE id = :id"
                    ),
                    {"id": job_id},
                ).one()
            assert visible.status == "queued"
            assert visible.score is None
            assert visible.lease_owner is not None
            assert 240 <= visible.delay <= 360
            started.set()
            assert release.wait(timeout=5)
            return json.dumps(
                {
                    "score": 3,
                    "reason": "Clear personal contribution and a result someone could check.",
                    "needs_a_person": False,
                }
            )

    holder = BlockingClient()
    other = ScriptedClient(
        [result("scored", score=4, reason="This write must not land.", raw_response="{}")]
    )

    def hold() -> None:
        with Session(engine) as session:
            run_once(session, holder)

    thread = threading.Thread(target=hold)
    thread.start()
    assert started.wait(timeout=5)
    with Session(engine) as session:
        run_once(session, other)
    release.set()
    thread.join(timeout=5)
    stored = job_row(engine, job_id)
    assert holder.calls == 1
    assert other.calls == 0
    assert stored.status == "scored"
    assert stored.score == 3
    assert stored.attempts == 1


def test_run_once_does_not_send_a_queued_audio_answer(monkeypatch, caplog):
    engine = prepare(monkeypatch)
    with Session(engine) as session:
        candidate = Candidate(role_id="backend-engineer", token_hash=hash_token(str(uuid4())))
        session.add(candidate)
        session.flush()
        submission = Submission(candidate_id=candidate.id, idempotency_hash=hash_token(str(uuid4())))
        session.add(submission)
        session.flush()
        answer = Answer(
            submission_id=submission.id,
            candidate_id=candidate.id,
            question_id="Q1",
            version=1,
            kind="audio",
            body_text=None,
            counts=True,
        )
        session.add(answer)
        session.flush()
        job = Job(answer_id=answer.id, status="queued", attempts=0)
        session.add(job)
        session.commit()
        job_id = job.id
    client = FakeScoringClient(["{}"])
    with caplog.at_level("INFO", logger="app.worker"):
        with Session(engine) as session:
            run_once(session, client)
    assert f"job {job_id} request model=None" in caplog.text
    assert f"job {job_id} skipped kind=audio" in caplog.text
    stored = job_row(engine, job_id)
    assert client.calls == 0
    assert stored.status == "queued"
    assert stored.attempts == 0
