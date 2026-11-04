import os
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.catalog import QUESTIONS
from app.main import app
from app.tokens import hash_token
from test_public import assert_no_forbidden_keys

ADMIN_URL = "postgresql://hiring:hiring@127.0.0.1:5433/hiring_desk"
TEST_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://hiring:hiring@127.0.0.1:5433/hiring_desk_test",
)


def reset_database(monkeypatch):
    with psycopg.connect(ADMIN_URL, autocommit=True) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            ("hiring_desk_test",),
        ).fetchone()
        if exists is None:
            connection.execute("CREATE DATABASE hiring_desk_test")
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = 'hiring_desk_test' AND pid <> pg_backend_pid()"
        )
    engine = create_engine(TEST_URL)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    monkeypatch.setenv("DATABASE_URL", TEST_URL)
    return engine


def six_text(key: str, role: str = "backend-engineer") -> dict[str, str]:
    return {
        "role_id": role,
        "idempotency_key": key,
        **{question["id"]: f"A specific answer for {question['id']}." for question in QUESTIONS},
    }


def candidate_count(engine) -> int:
    with engine.connect() as connection:
        return connection.execute(text("SELECT count(*) FROM candidates")).scalar_one()


def test_incomplete_submit_creates_no_candidate(monkeypatch):
    engine = reset_database(monkeypatch)
    with TestClient(app) as client:
        missing = client.post("/interviews", data={**six_text("missing-one"), "Q6": ""})
        whitespace = client.post(
            "/interviews",
            data={**six_text("blank-one"), "Q1": "   "},
        )
        empty_audio = client.post(
            "/interviews",
            data={key: value for key, value in six_text("empty-audio").items() if key != "Q3"},
            files={"Q3": ("answer.webm", b"", "audio/webm")},
        )
    assert missing.status_code == 422
    assert whitespace.status_code == 422
    assert empty_audio.status_code == 422
    assert candidate_count(engine) == 0


def test_six_text_answers_create_one_candidate_and_the_receipt(monkeypatch):
    engine = reset_database(monkeypatch)
    key = f"submit-{uuid4()}"
    with TestClient(app) as client:
        response = client.post("/interviews", data=six_text(key))
    body = response.json()
    assert response.status_code == 200
    assert body["receipt"] == "Your answer arrived."
    assert body["answers"] == [
        {"question_id": question["id"], "prompt": question["prompt"]} for question in QUESTIONS
    ]
    assert_no_forbidden_keys(body)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    with engine.connect() as connection:
        stored = connection.execute(text("SELECT token_hash FROM candidates")).scalar_one()
        jobs = connection.execute(
            text(
                "SELECT j.status, j.score FROM jobs j "
                "JOIN answers a ON a.id = j.answer_id WHERE a.counts ORDER BY a.question_id"
            )
        ).all()
        counting = connection.execute(
            text("SELECT count(*) FROM answers WHERE counts")
        ).scalar_one()
    assert stored == hash_token(key)
    assert key not in stored
    assert candidate_count(engine) == 1
    assert counting == 6
    assert jobs == [("queued", None)] * 6


def test_audio_answer_is_needs_a_person_without_a_score(monkeypatch):
    engine = reset_database(monkeypatch)
    payload = six_text(f"audio-{uuid4()}")
    del payload["Q5"]
    with TestClient(app) as client:
        response = client.post(
            "/interviews",
            data=payload,
            files={"Q5": ("answer.webm", b"\x1a\x45\xdf\xa3", "audio/webm")},
        )
    assert response.status_code == 200
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT j.status, j.score, j.attempts, j.model, j.called_at, a.audio_path "
                "FROM jobs j JOIN answers a ON a.id = j.answer_id "
                "WHERE a.question_id = 'Q5'"
            )
        ).one()
    assert row.status == "needs_a_person"
    assert row.score is None
    assert row.attempts == 0
    assert row.model is None
    assert row.called_at is None
    assert (os.path.join(os.environ["AUDIO_DIR"], row.audio_path)) and os.path.getsize(
        os.path.join(os.environ["AUDIO_DIR"], row.audio_path)
    ) > 0


def test_resubmit_keeps_the_old_row_and_clears_its_score(monkeypatch):
    engine = reset_database(monkeypatch)
    first = f"first-{uuid4()}"
    second = f"second-{uuid4()}"
    with TestClient(app) as client:
        created = client.post("/interviews", data=six_text(first))
        assert created.status_code == 200
        client.cookies.set("hd_candidate", first)
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE jobs SET status = 'scored', score = 3, reason = 'because', "
                    "raw_response = '{\"score\": 4}' "
                    "WHERE answer_id = (SELECT id FROM answers WHERE question_id = 'Q1' AND counts)"
                )
            )
        resubmit = client.post("/interviews/resubmit", data=six_text(second))
        replay = client.post("/interviews/resubmit", data=six_text(second))
    assert resubmit.status_code == 200
    assert replay.status_code == 200
    assert replay.json() == resubmit.json()
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT a.question_id, a.version, a.counts, j.status, j.score, j.reason, "
                "j.raw_response, j.last_error "
                "FROM answers a JOIN jobs j ON j.answer_id = a.id "
                "ORDER BY a.question_id, a.version"
            )
        ).all()
    old_q1 = next(row for row in rows if row.question_id == "Q1" and row.version == 1)
    new_q1 = next(row for row in rows if row.question_id == "Q1" and row.version == 2)
    old_q2 = next(row for row in rows if row.question_id == "Q2" and row.version == 1)
    assert old_q1.counts is False
    assert old_q1.status == "scored"
    assert old_q1.score is None
    assert old_q1.reason is None
    assert old_q1.raw_response is None
    assert new_q1.counts is True
    assert old_q2.counts is False
    assert old_q2.status == "failed"
    assert old_q2.last_error == "superseded"
    assert sum(1 for row in rows if row.counts) == 6
    assert len(rows) == 12


def test_replaying_the_submit_key_does_not_create_a_second_candidate(monkeypatch):
    engine = reset_database(monkeypatch)
    key = f"replay-{uuid4()}"
    with TestClient(app) as client:
        first = client.post("/interviews", data=six_text(key))
        second = client.post("/interviews", data=six_text(key))
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json() == first.json()
    assert candidate_count(engine) == 1


def test_second_first_submit_returns_409(monkeypatch):
    engine = reset_database(monkeypatch)
    first = f"held-{uuid4()}"
    with TestClient(app) as client:
        created = client.post("/interviews", data=six_text(first))
        assert created.status_code == 200
        client.cookies.set("hd_candidate", first)
        again = client.post("/interviews", data=six_text(f"other-{uuid4()}"))
    assert again.status_code == 409
    assert again.json()["detail"] == (
        "This browser already has an interview. Submit again to replace the answers."
    )
    assert candidate_count(engine) == 1


def test_resubmit_cannot_change_the_role(monkeypatch):
    engine = reset_database(monkeypatch)
    key = f"role-{uuid4()}"
    with TestClient(app) as client:
        bare = client.post("/interviews/resubmit", data=six_text(f"no-cookie-{uuid4()}"))
        created = client.post("/interviews", data=six_text(key))
        assert created.status_code == 200
        client.cookies.set("hd_candidate", key)
        changed = client.post(
            "/interviews/resubmit",
            data=six_text(f"move-{uuid4()}", role="sales-executive"),
        )
    assert bare.status_code == 401
    assert changed.status_code == 409
    assert changed.json()["detail"] == "This interview stays on the original role."
    with engine.connect() as connection:
        role_id = connection.execute(text("SELECT role_id FROM candidates")).scalar_one()
        answers = connection.execute(text("SELECT count(*) FROM answers")).scalar_one()
    assert role_id == "backend-engineer"
    assert answers == 6
