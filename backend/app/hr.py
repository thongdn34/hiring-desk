import os
import secrets
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import ROLES
from app.db import open_session
from app.models import Answer, Candidate, HrSession, Job, Override, Question, Role
from app.tokens import hash_token

router = APIRouter()

NO_SESSION = "This browser has no HR session."
RETRY_DETAIL = "Only a current failed answer can be retried."


class OverrideInput(BaseModel):
    score: int
    reason: str


def _require(session: Session, request: Request) -> None:
    raw = request.cookies.get("hd_hr")
    if not raw:
        raise HTTPException(status_code=401, detail=NO_SESSION)
    found = session.scalar(select(HrSession).where(HrSession.token_hash == hash_token(raw)))
    if found is None:
        raise HTTPException(status_code=401, detail=NO_SESSION)


def _suggestion(job: Job) -> dict[str, object] | None:
    if job.status == "scored" and job.score is not None:
        return {"score": job.score, "reason": job.reason}
    return None


@router.post("/hr/session")
def create_session(request: Request) -> JSONResponse:
    raw = secrets.token_hex(32)
    with open_session() as session:
        session.add(HrSession(token_hash=hash_token(raw)))
        session.commit()
    response = JSONResponse({"mock": True, "label": "Mock sign-in"})
    response.set_cookie(
        key="hd_hr",
        value=raw,
        httponly=True,
        samesite="lax",
        path="/",
        secure=request.url.scheme == "https",
    )
    return response


@router.get("/hr/roles")
def list_roles(request: Request) -> list[dict[str, str]]:
    order = {role["id"]: index for index, role in enumerate(ROLES)}
    with open_session() as session:
        _require(session, request)
        roles = session.scalars(select(Role)).all()
    roles.sort(key=lambda role: order.get(role.id, len(order)))
    return [{"id": role.id, "name": role.name} for role in roles]


@router.get("/hr/roles/{role_id}/board")
def role_board(role_id: str, request: Request) -> dict[str, object]:
    with open_session() as session:
        _require(session, request)
        if session.get(Role, role_id) is None:
            raise HTTPException(status_code=404, detail="Role not found")
        candidates = session.scalars(
            select(Candidate)
            .where(Candidate.role_id == role_id)
            .order_by(Candidate.created_at, Candidate.id)
        ).all()
        payload = []
        for candidate in candidates:
            rows = session.execute(
                select(Answer, Question, Job)
                .join(Question, Question.id == Answer.question_id)
                .outerjoin(Job, Job.answer_id == Answer.id)
                .where(Answer.candidate_id == candidate.id)
                .order_by(Question.position, Answer.version)
            ).all()
            answers = []
            for answer, question, job in rows:
                override = session.scalar(
                    select(Override)
                    .where(Override.answer_id == answer.id)
                    .order_by(Override.created_at.desc(), Override.id.desc())
                )
                answers.append(
                    {
                        "id": str(answer.id),
                        "question_id": answer.question_id,
                        "version": answer.version,
                        "prompt": question.prompt,
                        "guide": question.guide,
                        "counts": answer.counts,
                        "kind": answer.kind,
                        "body_text": answer.body_text if answer.kind == "text" else None,
                        "audio_url": (
                            f"/hr/answers/{answer.id}/audio" if answer.kind == "audio" else None
                        ),
                        "job": (
                            None
                            if job is None
                            else {
                                "id": str(job.id),
                                "status": job.status,
                                "attempts": job.attempts,
                                "last_error": job.last_error,
                                "suggestion": _suggestion(job),
                            }
                        ),
                        "override": (
                            None
                            if override is None
                            else {
                                "score": override.score,
                                "reason": override.reason,
                                "created_at": override.created_at.isoformat(),
                            }
                        ),
                    }
                )
            payload.append(
                {
                    "id": str(candidate.id),
                    "pack_id": candidate.pack_id,
                    "created_at": candidate.created_at.isoformat(),
                    "answers": answers,
                }
            )
    return {"candidates": payload}


@router.get("/hr/answers/{answer_id}/audio")
def answer_audio(answer_id: UUID, request: Request) -> FileResponse:
    with open_session() as session:
        _require(session, request)
        answer = session.get(Answer, answer_id)
        if answer is None or answer.kind != "audio" or not answer.audio_path:
            raise HTTPException(status_code=404, detail="Audio not found.")
        root = Path(os.environ["AUDIO_DIR"]).resolve()
        path = (root / answer.audio_path).resolve()
        if root not in path.parents or not path.is_file():
            raise HTTPException(status_code=404, detail="Audio not found.")
        media_type = answer.content_type or "application/octet-stream"
    return FileResponse(path, media_type=media_type)


@router.post("/hr/answers/{answer_id}/override")
def override_answer(answer_id: UUID, body: OverrideInput, request: Request) -> dict[str, object]:
    with open_session() as session:
        _require(session, request)
        reason = body.reason.strip()
        if isinstance(body.score, bool) or not 1 <= body.score <= 4:
            raise HTTPException(status_code=422, detail="Score must be an integer from 1 to 4.")
        if not reason:
            raise HTTPException(status_code=422, detail="A reason is required.")
        answer = session.get(Answer, answer_id)
        if answer is None:
            raise HTTPException(status_code=404, detail="Answer not found.")
        if not answer.counts:
            raise HTTPException(status_code=409, detail="Only a current answer can be overridden.")
        session.add(Override(answer_id=answer.id, score=body.score, reason=reason))
        session.commit()
    return {"score": body.score, "reason": reason}


@router.post("/hr/jobs/{job_id}/retry")
def retry_job(job_id: UUID, request: Request) -> dict[str, str]:
    with open_session() as session:
        _require(session, request)
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        answer = session.get(Answer, job.answer_id)
        if answer is None or job.status != "failed" or not answer.counts:
            raise HTTPException(status_code=409, detail=RETRY_DETAIL)
        job.status = "queued"
        job.attempts = 0
        job.last_error = None
        job.lease_owner = None
        job.lease_expires_at = None
        job.score = None
        job.reason = None
        job.raw_response = None
        session.commit()
    return {"status": "queued"}
