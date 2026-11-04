from fastapi import APIRouter, Cookie, HTTPException
from sqlalchemy import select

from app.catalog import ROLES
from app.db import open_session
from app.models import Answer, Candidate, Question, Role, Submission
from app.tokens import hash_token

router = APIRouter()


def to_public_question(question: Question) -> dict[str, object]:
    return {"id": question.id, "position": question.position, "prompt": question.prompt}


@router.get("/roles")
def list_roles() -> list[dict[str, str]]:
    order = {role["id"]: index for index, role in enumerate(ROLES)}
    with open_session() as session:
        roles = session.scalars(select(Role)).all()
    roles.sort(key=lambda role: order.get(role.id, len(order)))
    return [{"id": role.id, "name": role.name} for role in roles]


@router.get("/roles/{role_id}/questions")
def list_questions(role_id: str) -> list[dict[str, object]]:
    with open_session() as session:
        if session.get(Role, role_id) is None:
            raise HTTPException(status_code=404, detail="Role not found")
        questions = session.scalars(select(Question).order_by(Question.position)).all()
        return [to_public_question(question) for question in questions]


@router.get("/interviews/current")
def current_interview(hd_candidate: str | None = Cookie(default=None)) -> dict[str, object]:
    if hd_candidate is None:
        raise HTTPException(status_code=401, detail="This browser has no interview.")
    with open_session() as session:
        candidate = session.scalar(
            select(Candidate).where(Candidate.token_hash == hash_token(hd_candidate))
        )
        if candidate is None:
            raise HTTPException(status_code=401, detail="This browser has no interview.")
        submission = session.scalar(
            select(Submission)
            .where(Submission.candidate_id == candidate.id)
            .order_by(Submission.created_at.desc())
        )
        answers: list[dict[str, str]] = []
        if submission is not None:
            rows = session.execute(
                select(Question)
                .join(Answer, Answer.question_id == Question.id)
                .where(Answer.submission_id == submission.id)
                .order_by(Question.position)
            ).scalars()
            answers = [
                {"question_id": question.id, "prompt": question.prompt} for question in rows
            ]
    return {"receipt": "Your answer arrived.", "answers": answers}
