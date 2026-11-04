import hashlib
import os
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.catalog import QUESTIONS, ROLES
from app.main import app
from app.models import Question
from app.public import to_public_question
from app.tokens import hash_token

ADMIN_URL = "postgresql://hiring:hiring@127.0.0.1:5433/hiring_desk"
TEST_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://hiring:hiring@127.0.0.1:5433/hiring_desk_test",
)
FORBIDDEN_KEYS = {"guide", "rubric", "score", "reason", "status", "job_status", "access_token", "token", "token_hash"}


def assert_no_forbidden_keys(value: object) -> None:
    if isinstance(value, dict):
        assert FORBIDDEN_KEYS.isdisjoint(value)
        for child in value.values():
            assert_no_forbidden_keys(child)
    elif isinstance(value, list):
        for child in value:
            assert_no_forbidden_keys(child)


def test_public_question_serializer_omits_the_grading_guide():
    question = Question(
        id="Q1",
        position=1,
        prompt="Tell us about a piece of work you are proud of. What was your part in it?",
        guide="1: Cannot name a piece of work, or describes the team's work with no personal part.",
    )

    payload = to_public_question(question)

    assert payload == {
        "id": "Q1",
        "position": 1,
        "prompt": "Tell us about a piece of work you are proud of. What was your part in it?",
    }
    assert "Cannot name a piece of work" not in str(payload)


def test_cookie_value_is_hashed_before_it_is_stored():
    raw = "browser-secret-token"

    digest = hash_token(raw)

    assert digest == hashlib.sha256(raw.encode()).hexdigest()
    assert digest != raw


def test_public_routes_hide_the_guide_and_current_interview_hides_scores(monkeypatch):
    with psycopg.connect(ADMIN_URL, autocommit=True) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            ("hiring_desk_test",),
        ).fetchone()
        if exists is None:
            connection.execute("CREATE DATABASE hiring_desk_test")
    engine = create_engine(TEST_URL)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    monkeypatch.setenv("DATABASE_URL", TEST_URL)
    raw_cookie = "browser-secret-token"
    candidate_id = uuid4()
    submission_id = uuid4()
    answer_id = uuid4()

    with TestClient(app) as client:
        roles = client.get("/roles")
        questions = client.get("/roles/backend-engineer/questions")
        missing = client.get("/interviews/current")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO candidates (id, role_id, token_hash) "
                    "VALUES (:id, 'backend-engineer', :token_hash)"
                ),
                {"id": candidate_id, "token_hash": hash_token(raw_cookie)},
            )
            connection.execute(
                text(
                    "INSERT INTO submissions (id, candidate_id, idempotency_hash) "
                    "VALUES (:id, :candidate_id, :idempotency_hash)"
                ),
                {
                    "id": submission_id,
                    "candidate_id": candidate_id,
                    "idempotency_hash": hash_token(raw_cookie),
                },
            )
            connection.execute(
                text(
                    "INSERT INTO answers "
                    "(id, submission_id, candidate_id, question_id, version, kind, body_text, counts) "
                    "VALUES (:id, :submission_id, :candidate_id, 'Q1', 1, 'text', 'hello', true)"
                ),
                {"id": answer_id, "submission_id": submission_id, "candidate_id": candidate_id},
            )
        client.cookies.set("hd_candidate", raw_cookie)
        current = client.get("/interviews/current")
        client.cookies.set("hd_candidate", "not-this-browser")
        stale = client.get("/interviews/current")
        client.cookies.set("hd_candidate", raw_cookie)
        unknown = client.get("/roles/missing-role/questions")
        with engine.connect() as connection:
            stored = connection.execute(text("SELECT token_hash FROM candidates")).scalar_one()

    assert roles.status_code == 200
    assert [(role["id"], role["name"]) for role in roles.json()] == [
        (role["id"], role["name"]) for role in ROLES
    ]
    assert_no_forbidden_keys(roles.json())

    assert questions.status_code == 200
    assert questions.json() == [
        {"id": question["id"], "position": question["position"], "prompt": question["prompt"]}
        for question in QUESTIONS
    ]
    assert_no_forbidden_keys(questions.json())
    assert unknown.status_code == 404

    assert missing.status_code == 401
    assert stale.status_code == 401
    assert_no_forbidden_keys(missing.json())

    assert current.status_code == 200
    assert current.json() == {
        "receipt": "Your answer arrived.",
        "answers": [
            {
                "question_id": "Q1",
                "prompt": "Tell us about a piece of work you are proud of. What was your part in it?",
            }
        ],
    }
    assert_no_forbidden_keys(current.json())
    assert stored == hash_token(raw_cookie)
    assert raw_cookie not in stored
