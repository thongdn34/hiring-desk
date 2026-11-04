import os
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.catalog import QUESTIONS, ROLES
from app.main import app
from app.models import Answer, Candidate, Job, Override, Submission
from app.tokens import hash_token
from app.worker import run_once
from fakes import FakeScoringClient
from test_claim import add_queued_job, prepare
from test_public import assert_no_forbidden_keys

VALID = (
    '{"score": 3, "reason": "Clear personal contribution and a result someone could check.", '
    '"needs_a_person": false}'
)
RETRY_DETAIL = "Only a current failed answer can be retried."


def sign_in(client: TestClient) -> str:
    response = client.post(
        "/hr/session",
        json={"email": "not-a-person@example.com", "password": "secret-pass", "name": "Pat"},
    )
    assert response.status_code == 200
    token = response.cookies.get("hd_hr")
    if not token:
        token = response.headers["set-cookie"].split("hd_hr=", 1)[1].split(";", 1)[0]
        client.cookies.set("hd_hr", token)
    return token


def test_hr_routes_require_a_session_and_sign_in_returns_only_the_mock_label(monkeypatch):
    engine = prepare(monkeypatch)
    missing = uuid4()
    with TestClient(app) as client:
        denied = [
            client.get("/hr/roles"),
            client.get("/hr/roles/backend-engineer/board"),
            client.get(f"/hr/answers/{missing}/audio"),
            client.post(f"/hr/answers/{missing}/override", json={"score": 1, "reason": "Because."}),
            client.post(f"/hr/jobs/{missing}/retry"),
        ]
        signed = client.post(
            "/hr/session",
            json={"email": "not-a-person@example.com", "password": "secret-pass", "name": "Pat"},
        )
    assert [item.status_code for item in denied] == [401, 401, 401, 401, 401]
    assert signed.status_code == 200
    assert signed.json() == {"mock": True, "label": "Mock sign-in"}
    assert_no_forbidden_keys(signed.json())
    assert "not-a-person@example.com" not in signed.text
    assert "secret-pass" not in signed.text
    assert "Pat" not in signed.text
    cookie = signed.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    token = signed.cookies.get("hd_hr") or signed.headers["set-cookie"].split("hd_hr=", 1)[1].split(";", 1)[0]
    assert token not in signed.text
    with engine.connect() as connection:
        stored = connection.execute(text("SELECT token_hash FROM hr_sessions")).scalar_one()
    assert stored == hash_token(token)
    assert token not in stored


def test_board_returns_every_version_the_guide_and_the_latest_override(monkeypatch):
    engine = prepare(monkeypatch)
    guide_sentence = QUESTIONS[0]["guide"][0]
    with Session(engine) as session:
        candidate = Candidate(role_id="backend-engineer", token_hash=hash_token(str(uuid4())))
        session.add(candidate)
        session.flush()
        submission = Submission(candidate_id=candidate.id, idempotency_hash=hash_token(str(uuid4())))
        session.add(submission)
        session.flush()
        old = Answer(
            submission_id=submission.id,
            candidate_id=candidate.id,
            question_id="Q1",
            version=1,
            kind="text",
            body_text="An older answer.",
            counts=False,
        )
        current = Answer(
            submission_id=submission.id,
            candidate_id=candidate.id,
            question_id="Q1",
            version=2,
            kind="text",
            body_text="I shipped the billing export and checked the totals.",
            counts=True,
        )
        audio = Answer(
            submission_id=submission.id,
            candidate_id=candidate.id,
            question_id="Q2",
            version=1,
            kind="audio",
            body_text=None,
            counts=True,
            content_type="audio/webm",
        )
        session.add_all([old, current, audio])
        session.flush()
        audio.audio_path = f"{audio.id}.upload"
        path = os.path.join(os.environ["AUDIO_DIR"], audio.audio_path)
        with open(path, "wb") as handle:
            handle.write(b"webm-bytes")
        session.add_all(
            [
                Job(
                    answer_id=old.id,
                    status="scored",
                    attempts=1,
                    score=None,
                    raw_response='{"score": 4}',
                ),
                Job(
                    answer_id=current.id,
                    status="scored",
                    attempts=1,
                    score=3,
                    reason="Clear personal contribution and a result someone could check.",
                    raw_response='{"score": 4}',
                ),
                Job(answer_id=audio.id, status="needs_a_person", attempts=0, last_error=None),
            ]
        )
        session.flush()
        session.add(Override(answer_id=current.id, score=1, reason="First reading."))
        session.flush()
        session.execute(
            text("UPDATE overrides SET created_at = now() - interval '2 minutes' WHERE reason = 'First reading.'")
        )
        session.add(Override(answer_id=current.id, score=2, reason="Second reading is the one that counts."))
        session.commit()
        candidate_id = candidate.id
        current_id = current.id
        audio_id = audio.id

    with TestClient(app) as client:
        sign_in(client)
        board = client.get("/hr/roles/backend-engineer/board")
        audio_response = client.get(f"/hr/answers/{audio_id}/audio")
        stranger = TestClient(app)
        stranger.cookies.set("hd_candidate", "someone-else")
        hidden = stranger.get(f"/hr/answers/{audio_id}/audio")
        missing = client.get(f"/hr/answers/{uuid4()}/audio")
    assert board.status_code == 200
    body = board.json()
    assert '{"score": 4}' not in board.text
    assert "raw_response" not in board.text
    assert body["candidates"][0]["id"] == str(candidate_id)
    versions = body["candidates"][0]["answers"]
    assert [item["version"] for item in versions] == [1, 2, 1]
    assert versions[0]["counts"] is False
    assert versions[0]["job"]["suggestion"] is None
    assert guide_sentence in versions[1]["guide"]
    assert versions[1]["counts"] is True
    assert versions[1]["body_text"] == "I shipped the billing export and checked the totals."
    assert versions[1]["job"]["suggestion"] == {
        "score": 3,
        "reason": "Clear personal contribution and a result someone could check.",
    }
    assert versions[1]["override"]["score"] == 2
    assert versions[1]["override"]["reason"] == "Second reading is the one that counts."
    assert versions[2]["kind"] == "audio"
    assert versions[2]["audio_url"] == f"/hr/answers/{audio_id}/audio"
    assert versions[2]["job"]["status"] == "needs_a_person"
    assert versions[2]["job"]["suggestion"] is None
    assert audio_response.status_code == 200
    assert audio_response.content == b"webm-bytes"
    assert hidden.status_code == 401
    assert missing.status_code == 404


def test_blank_override_is_rejected_and_the_worker_does_not_change_a_stored_one(monkeypatch):
    engine = prepare(monkeypatch)
    job_id, answer_id = add_queued_job(engine)
    with TestClient(app) as client:
        sign_in(client)
        blank = client.post(f"/hr/answers/{answer_id}/override", json={"score": 2, "reason": "   "})
        stored = client.post(
            f"/hr/answers/{answer_id}/override",
            json={"score": 2, "reason": "HR read the answer."},
        )
    assert blank.status_code == 422
    assert stored.status_code == 200
    with engine.connect() as connection:
        before = connection.execute(
            text("SELECT id, score, reason FROM overrides WHERE answer_id = :id"),
            {"id": answer_id},
        ).one()
        job_before = connection.execute(
            text("SELECT status, score FROM jobs WHERE id = :id"),
            {"id": job_id},
        ).one()
    assert job_before.status == "queued"
    assert job_before.score is None
    with Session(engine) as session:
        run_once(session, FakeScoringClient([VALID]))
    with engine.connect() as connection:
        after = connection.execute(
            text("SELECT id, score, reason FROM overrides WHERE answer_id = :id"),
            {"id": answer_id},
        ).one()
        job_after = connection.execute(
            text("SELECT status, score FROM jobs WHERE id = :id"),
            {"id": job_id},
        ).one()
    assert after == before
    assert job_after.status == "scored"
    assert job_after.score == 3


def test_retry_requeues_only_a_current_failed_job(monkeypatch):
    engine = prepare(monkeypatch)
    job_id, _answer_id = add_queued_job(engine)
    other_id, _other_answer = add_queued_job(engine, counts=False)
    queued_id, _queued_answer = add_queued_job(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE jobs SET status = 'failed', attempts = 4, last_error = 'model down', "
                "score = 2, raw_response = '{\"score\": 2}', lease_owner = 'worker', "
                "lease_expires_at = now() WHERE id = :id"
            ),
            {"id": job_id},
        )
        connection.execute(
            text("UPDATE jobs SET status = 'failed', last_error = 'superseded' WHERE id = :id"),
            {"id": other_id},
        )
    with TestClient(app) as client:
        sign_in(client)
        denied = client.post(f"/hr/jobs/{queued_id}/retry")
        old = client.post(f"/hr/jobs/{other_id}/retry")
        accepted = client.post(f"/hr/jobs/{job_id}/retry")
    assert denied.status_code == 409
    assert denied.json()["detail"] == RETRY_DETAIL
    assert old.status_code == 409
    assert old.json()["detail"] == RETRY_DETAIL
    assert accepted.status_code == 200
    with engine.connect() as connection:
        current = connection.execute(
            text(
                "SELECT status, attempts, score, reason, raw_response, last_error, lease_owner, "
                "lease_expires_at FROM jobs WHERE id = :id"
            ),
            {"id": job_id},
        ).one()
        untouched = connection.execute(
            text("SELECT status, last_error FROM jobs WHERE id = :id"),
            {"id": other_id},
        ).one()
        still_queued = connection.execute(
            text("SELECT status FROM jobs WHERE id = :id"),
            {"id": queued_id},
        ).scalar_one()
    assert current.status == "queued"
    assert current.attempts == 0
    assert current.score is None
    assert current.reason is None
    assert current.raw_response is None
    assert current.last_error is None
    assert current.lease_owner is None
    assert current.lease_expires_at is None
    assert untouched.status == "failed"
    assert untouched.last_error == "superseded"
    assert still_queued == "queued"


def test_hr_session_cookie_and_answer_checks_reject_the_other_cases(monkeypatch):
    engine = prepare(monkeypatch)
    _job_id, answer_id = add_queued_job(engine, counts=False)
    missing = uuid4()
    with Session(engine) as session:
        candidate = Candidate(role_id="backend-engineer", token_hash=hash_token(str(uuid4())))
        session.add(candidate)
        session.flush()
        submission = Submission(candidate_id=candidate.id, idempotency_hash=hash_token(str(uuid4())))
        session.add(submission)
        session.flush()
        audio = Answer(
            submission_id=submission.id,
            candidate_id=candidate.id,
            question_id="Q2",
            version=1,
            kind="audio",
            counts=True,
            audio_path="../outside.txt",
            content_type="audio/webm",
        )
        session.add(audio)
        session.commit()
        audio_id = audio.id
    with TestClient(app) as client:
        client.cookies.set("hd_hr", "not-a-session")
        unknown_cookie = client.get("/hr/roles")
        sign_in(client)
        roles = client.get("/hr/roles")
        missing_role = client.get("/hr/roles/not-a-role/board")
        missing_audio = client.get(f"/hr/answers/{missing}/audio")
        escaped_audio = client.get(f"/hr/answers/{audio_id}/audio")
        bad_score = client.post(f"/hr/answers/{answer_id}/override", json={"score": 9, "reason": "Checked."})
        missing_answer = client.post(
            f"/hr/answers/{missing}/override",
            json={"score": 2, "reason": "Checked."},
        )
        old_answer = client.post(
            f"/hr/answers/{answer_id}/override",
            json={"score": 2, "reason": "Checked."},
        )
        missing_job = client.post(f"/hr/jobs/{missing}/retry")
    assert unknown_cookie.status_code == 401
    assert unknown_cookie.json()["detail"] == "This browser has no HR session."
    assert roles.status_code == 200
    assert roles.json() == [{"id": role["id"], "name": role["name"]} for role in ROLES]
    assert missing_role.status_code == 404
    assert missing_audio.status_code == 404
    assert escaped_audio.status_code == 404
    assert bad_score.status_code == 422
    assert missing_answer.status_code == 404
    assert old_answer.status_code == 409
    assert old_answer.json()["detail"] == "Only a current answer can be overridden."
    assert missing_job.status_code == 404


def test_board_returns_the_pack_id_and_a_null_job_for_an_answer_without_one(monkeypatch):
    engine = prepare(monkeypatch)
    with Session(engine) as session:
        candidate = Candidate(
            role_id="sales-executive",
            token_hash=hash_token(str(uuid4())),
            pack_id="C2052",
        )
        session.add(candidate)
        session.flush()
        submission = Submission(candidate_id=candidate.id, idempotency_hash=hash_token("A022"))
        session.add(submission)
        session.flush()
        session.add(
            Answer(
                submission_id=submission.id,
                candidate_id=candidate.id,
                question_id="Q3",
                version=1,
                kind="text",
                body_text="The first recording.",
                counts=False,
                pack_answer_id="A022",
            )
        )
        session.commit()

    with TestClient(app) as client:
        sign_in(client)
        board = client.get("/hr/roles/sales-executive/board")

    assert board.status_code == 200
    candidate_body = board.json()["candidates"][0]
    assert candidate_body["pack_id"] == "C2052"
    assert candidate_body["answers"][0]["body_text"] == "The first recording."
    assert candidate_body["answers"][0]["counts"] is False
    assert candidate_body["answers"][0]["job"] is None
