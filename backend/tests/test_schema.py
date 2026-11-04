import os

import psycopg
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.catalog import QUESTIONS, ROLES
from app.db import init_database
from app.main import app

ADMIN_URL = "postgresql://hiring:hiring@127.0.0.1:5433/hiring_desk"
TEST_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://hiring:hiring@127.0.0.1:5433/hiring_desk_test",
)


def ensure_test_database() -> None:
    with psycopg.connect(ADMIN_URL, autocommit=True) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            ("hiring_desk_test",),
        ).fetchone()
        if exists is None:
            connection.execute("CREATE DATABASE hiring_desk_test")


def test_test_database_has_schema_and_seeded_catalog(monkeypatch):
    ensure_test_database()
    engine = create_engine(TEST_URL)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    monkeypatch.setenv("DATABASE_URL", TEST_URL)

    with TestClient(app):
        pass

    with engine.connect() as connection:
        roles = connection.execute(text("SELECT id, name FROM roles")).all()
        questions = connection.execute(
            text("SELECT id, position, prompt, guide FROM questions ORDER BY position")
        ).all()
        tables = {
            row[0]
            for row in connection.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        }
        candidate_columns = {
            row[0]
            for row in connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'candidates'"
                )
            )
        }
        answer_columns = {
            row[0]
            for row in connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'answers'"
                )
            )
        }
        answer_index = connection.execute(
            text(
                "SELECT indexdef FROM pg_indexes "
                "WHERE tablename = 'answers' AND indexname = 'uq_answers_one_counting'"
            )
        ).scalar_one()
        job_score = connection.execute(
            text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_jobs_score'")
        ).scalar_one()
        override_score = connection.execute(
            text(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conname = 'ck_overrides_score'"
            )
        ).scalar_one()

    assert tables >= {
        "roles",
        "questions",
        "candidates",
        "submissions",
        "answers",
        "jobs",
        "overrides",
        "hr_sessions",
    }
    assert "suggestions" not in tables
    assert "name" not in candidate_columns
    assert "email" not in candidate_columns
    assert "pack_id" in candidate_columns
    assert "pack_answer_id" in answer_columns
    assert_unique_nullable(engine, "candidates", "pack_id")
    assert_unique_nullable(engine, "answers", "pack_answer_id")
    assert sorted((role.id, role.name) for role in roles) == sorted(
        (role["id"], role["name"]) for role in ROLES
    )
    assert [(row.id, row.position, row.prompt) for row in questions] == [
        (question["id"], question["position"], question["prompt"]) for question in QUESTIONS
    ]
    for question, row in zip(QUESTIONS, questions, strict=True):
        for line in question["guide"]:
            assert line in row.guide
    assert "UNIQUE" in answer_index.upper()
    assert "counts" in answer_index
    assert "1" in job_score and "4" in job_score
    assert "1" in override_score and "4" in override_score

    init_database(TEST_URL)
    with engine.connect() as connection:
        count = connection.execute(text("SELECT count(*) FROM roles")).scalar_one()
    assert count == 5


def test_existing_tables_gain_the_pack_columns():
    ensure_test_database()
    engine = create_engine(TEST_URL)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    init_database(TEST_URL)
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE candidates DROP COLUMN IF EXISTS pack_id"))
        connection.execute(text("ALTER TABLE answers DROP COLUMN IF EXISTS pack_answer_id"))
    init_database(TEST_URL)
    assert_unique_nullable(engine, "candidates", "pack_id")
    assert_unique_nullable(engine, "answers", "pack_answer_id")


def assert_unique_nullable(engine, table: str, column: str) -> None:
    with engine.connect() as connection:
        nullable = connection.execute(
            text(
                "SELECT is_nullable FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = :table AND column_name = :column"
            ),
            {"table": table, "column": column},
        ).scalar_one_or_none()
        unique = connection.execute(
            text(
                "SELECT 1 FROM pg_index index "
                "JOIN pg_class table_class ON table_class.oid = index.indrelid "
                "JOIN pg_attribute attribute ON attribute.attrelid = table_class.oid "
                "AND attribute.attnum = ANY(index.indkey) "
                "WHERE table_class.relname = :table AND attribute.attname = :column "
                "AND index.indisunique"
            ),
            {"table": table, "column": column},
        ).scalar_one_or_none()
    assert nullable == "YES"
    assert unique == 1
