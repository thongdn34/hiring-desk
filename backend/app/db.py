import os
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.catalog import QUESTIONS, ROLES
from app.models import Base, Question, Role


def seed_catalog(session: Session) -> None:
    for role in ROLES:
        session.merge(Role(id=role["id"], name=role["name"]))
    for question in QUESTIONS:
        lines = question["guide"]
        if not isinstance(lines, list):
            raise TypeError("question guide must be a list of lines")
        guide = "\n".join(f"{number}: {line}" for number, line in enumerate(lines, start=1))
        session.merge(
            Question(
                id=str(question["id"]),
                position=int(question["position"]),
                prompt=str(question["prompt"]),
                guide=guide,
            )
        )


@contextmanager
def open_session():
    engine = create_engine(os.environ["DATABASE_URL"])
    with Session(engine) as session:
        yield session


def ensure_pack_columns(engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE candidates ADD COLUMN IF NOT EXISTS pack_id VARCHAR"))
        connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_candidates_pack_id ON candidates (pack_id)"
            )
        )
        connection.execute(text("ALTER TABLE answers ADD COLUMN IF NOT EXISTS pack_answer_id VARCHAR"))
        connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_answers_pack_answer_id "
                "ON answers (pack_answer_id)"
            )
        )


def init_database(url: str) -> None:
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    ensure_pack_columns(engine)
    with Session(engine) as session:
        seed_catalog(session)
        session.commit()
