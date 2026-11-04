import os
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.catalog import QUESTIONS
from app.db import open_session
from app.models import Answer, Candidate, Job, Question, Role, Submission
from app.tokens import hash_token

router = APIRouter()

QUESTION_IDS = [str(question["id"]) for question in QUESTIONS]
ALLOWED_TYPES = {"audio/mpeg", "audio/mp4", "audio/wav", "audio/webm", "audio/ogg"}
ALLOWED_EXTENSIONS = {"mp3", "m4a", "wav", "webm", "ogg"}
MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_REQUEST_BYTES = 95 * 1024 * 1024
RECEIPT = "Your answer arrived."
ALREADY_HAS_INTERVIEW = (
    "This browser already has an interview. Submit again to replace the answers."
)
ROLE_STAYS = "This interview stays on the original role."
NO_INTERVIEW = "This browser has no interview."
MISSING_ANSWER = "Every question needs an answer."


@dataclass
class PreparedAnswer:
    question_id: str
    kind: str
    body_text: str | None
    content_type: str | None
    audio_bytes: bytes | None


def receipt_for(session: Session, submission_id) -> dict[str, object]:
    rows = session.execute(
        select(Question)
        .join(Answer, Answer.question_id == Question.id)
        .where(Answer.submission_id == submission_id)
        .order_by(Question.position)
    ).scalars()
    return {
        "receipt": RECEIPT,
        "answers": [{"question_id": question.id, "prompt": question.prompt} for question in rows],
    }


def _allowed_audio(upload: UploadFile) -> bool:
    content_type = (upload.content_type or "").split(";", 1)[0].strip().lower()
    filename = upload.filename or ""
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension and extension not in ALLOWED_EXTENSIONS:
        return False
    if content_type in ALLOWED_TYPES:
        return True
    return content_type in {"", "application/octet-stream"} and extension in ALLOWED_EXTENSIONS


async def parse_interview_form(request: Request) -> tuple[str, str, list[PreparedAnswer]]:
    raw_length = request.headers.get("content-length")
    if raw_length is not None and raw_length.isdigit() and int(raw_length) > MAX_REQUEST_BYTES:
        raise HTTPException(status_code=413, detail="The interview is too large.")
    form = await request.form()
    role_value = form.get("role_id")
    key_value = form.get("idempotency_key")
    if not isinstance(role_value, str) or not role_value.strip():
        raise HTTPException(status_code=422, detail="Role and idempotency key are required.")
    if not isinstance(key_value, str) or not key_value.strip():
        raise HTTPException(status_code=422, detail="Role and idempotency key are required.")
    prepared: list[PreparedAnswer] = []
    total = 0
    for question_id in QUESTION_IDS:
        if question_id not in form:
            raise HTTPException(status_code=422, detail=MISSING_ANSWER)
        value = form[question_id]
        if isinstance(value, UploadFile):
            data = await value.read()
            total += len(data)
            if len(data) > MAX_FILE_BYTES or total > MAX_REQUEST_BYTES:
                raise HTTPException(status_code=422, detail="An audio answer is too large.")
            if len(data) == 0 or not _allowed_audio(value):
                raise HTTPException(status_code=422, detail=MISSING_ANSWER)
            prepared.append(
                PreparedAnswer(
                    question_id=question_id,
                    kind="audio",
                    body_text=None,
                    content_type=(value.content_type or "").split(";", 1)[0].strip().lower(),
                    audio_bytes=data,
                )
            )
        else:
            body = str(value).strip()
            if not body:
                raise HTTPException(status_code=422, detail=MISSING_ANSWER)
            prepared.append(
                PreparedAnswer(
                    question_id=question_id,
                    kind="text",
                    body_text=body,
                    content_type=None,
                    audio_bytes=None,
                )
            )
    return role_value.strip(), key_value.strip(), prepared


def _supersede(session: Session, candidate: Candidate) -> dict[str, int]:
    current = session.scalars(
        select(Answer)
        .where(Answer.candidate_id == candidate.id, Answer.counts.is_(True))
        .with_for_update()
    ).all()
    versions: dict[str, int] = {}
    for answer in current:
        versions[answer.question_id] = answer.version + 1
        answer.counts = False
        job = session.scalar(select(Job).where(Job.answer_id == answer.id))
        if job is None:
            continue
        if job.status == "queued":
            job.status = "failed"
            job.last_error = "superseded"
            job.lease_owner = None
            job.lease_expires_at = None
        job.score = None
        job.reason = None
        job.raw_response = None
    session.flush()
    return versions


def record_submission(
    session: Session,
    *,
    candidate: Candidate | None,
    role_id: str,
    raw_key: str,
    answers: list[PreparedAnswer],
    written: list[Path],
) -> dict[str, object]:
    digest = hash_token(raw_key)
    versions = {question_id: 1 for question_id in QUESTION_IDS}
    if candidate is None:
        candidate = Candidate(role_id=role_id, token_hash=digest)
        session.add(candidate)
        session.flush()
    else:
        versions.update(_supersede(session, candidate))
    submission = Submission(candidate_id=candidate.id, idempotency_hash=digest)
    session.add(submission)
    session.flush()
    directory = Path(os.environ["AUDIO_DIR"])
    for item in answers:
        answer_id = uuid4()
        audio_path = None
        if item.kind == "audio":
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"{answer_id}.upload"
            path.write_bytes(item.audio_bytes or b"")
            written.append(path)
            audio_path = path.name
        session.add(
            Answer(
                id=answer_id,
                submission_id=submission.id,
                candidate_id=candidate.id,
                question_id=item.question_id,
                version=versions.get(item.question_id, 1),
                kind=item.kind,
                body_text=item.body_text,
                audio_path=audio_path,
                content_type=item.content_type,
                counts=True,
            )
        )
        session.add(
            Job(
                answer_id=answer_id,
                status="queued" if item.kind == "text" else "needs_a_person",
                attempts=0,
            )
        )
    session.flush()
    return receipt_for(session, submission.id)


def _set_candidate_cookie(response: JSONResponse, request: Request, raw_key: str) -> None:
    response.set_cookie(
        key="hd_candidate",
        value=raw_key,
        httponly=True,
        samesite="lax",
        path="/",
        secure=request.url.scheme == "https",
    )


def _discard(written: list[Path]) -> None:
    for path in written:
        path.unlink(missing_ok=True)


@router.post("/interviews")
async def post_interview(request: Request) -> JSONResponse:
    role_id, raw_key, answers = await parse_interview_form(request)
    written: list[Path] = []
    try:
        with open_session() as session:
            if session.get(Role, role_id) is None:
                raise HTTPException(status_code=422, detail="Role not found")
            digest = hash_token(raw_key)
            existing = session.scalar(
                select(Submission).where(Submission.idempotency_hash == digest)
            )
            cookie_key = None
            if existing is not None:
                body = receipt_for(session, existing.id)
                candidate = session.get(Candidate, existing.candidate_id)
                if candidate is not None and candidate.token_hash == digest:
                    cookie_key = raw_key
            else:
                raw_cookie = request.cookies.get("hd_candidate")
                if raw_cookie:
                    holder = session.scalar(
                        select(Candidate).where(Candidate.token_hash == hash_token(raw_cookie))
                    )
                    if holder is not None:
                        raise HTTPException(status_code=409, detail=ALREADY_HAS_INTERVIEW)
                body = record_submission(
                    session,
                    candidate=None,
                    role_id=role_id,
                    raw_key=raw_key,
                    answers=answers,
                    written=written,
                )
                cookie_key = raw_key
            session.commit()
    except Exception:
        _discard(written)
        raise
    response = JSONResponse(body)
    if cookie_key is not None:
        _set_candidate_cookie(response, request, cookie_key)
    return response


@router.post("/interviews/resubmit")
async def post_resubmit(request: Request) -> JSONResponse:
    raw_cookie = request.cookies.get("hd_candidate")
    if not raw_cookie:
        raise HTTPException(status_code=401, detail=NO_INTERVIEW)
    role_id, raw_key, answers = await parse_interview_form(request)
    written: list[Path] = []
    try:
        with open_session() as session:
            candidate = session.scalar(
                select(Candidate).where(Candidate.token_hash == hash_token(raw_cookie))
            )
            if candidate is None:
                raise HTTPException(status_code=401, detail=NO_INTERVIEW)
            if role_id != candidate.role_id:
                raise HTTPException(status_code=409, detail=ROLE_STAYS)
            digest = hash_token(raw_key)
            existing = session.scalar(
                select(Submission).where(Submission.idempotency_hash == digest)
            )
            if existing is not None:
                if existing.candidate_id != candidate.id:
                    raise HTTPException(status_code=409, detail=ALREADY_HAS_INTERVIEW)
                body = receipt_for(session, existing.id)
            else:
                body = record_submission(
                    session,
                    candidate=candidate,
                    role_id=role_id,
                    raw_key=raw_key,
                    answers=answers,
                    written=written,
                )
            session.commit()
    except Exception:
        _discard(written)
        raise
    return JSONResponse(body)
