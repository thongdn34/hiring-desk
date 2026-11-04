import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import QUESTIONS, ROLES
from app.models import Answer, Candidate, Job, Submission
from app.tokens import hash_token

ROLE_IDS = {role["name"]: role["id"] for role in ROLES}
QUESTION_IDS = {str(question["id"]) for question in QUESTIONS}


def seed_pack(session: Session, answers_dir: Path, audio_dir: Path) -> None:
    records = _records(Path(answers_dir))
    records.sort(key=lambda item: (item["candidate_id"], item["submitted_at"], item["answer_id"]))
    audio_root = Path(audio_dir)
    audio_root.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    try:
        for record in records:
            if session.scalar(select(Answer.id).where(Answer.pack_answer_id == record["answer_id"])):
                continue
            candidate = _candidate(session, record)
            _clear_older_counting(session, candidate.id, record)
            submission = Submission(
                candidate_id=candidate.id,
                idempotency_hash=hash_token(record["answer_id"]),
            )
            session.add(submission)
            session.flush()
            answer = Answer(
                submission_id=submission.id,
                candidate_id=candidate.id,
                question_id=record["question_id"],
                version=_next_version(session, candidate.id, record["question_id"]),
                kind="audio" if record["audio_file"] and not record["body"] else "text",
                body_text=record["body"] or None,
                counts=_counts(session, candidate.id, record),
                pack_answer_id=record["answer_id"],
                created_at=record["submitted_at"],
            )
            if answer.kind == "audio":
                source = Path(answers_dir) / record["audio_file"]
                session.add(answer)
                session.flush()
                destination = audio_root / f"{answer.id}.m4a"
                destination.write_bytes(source.read_bytes())
                written.append(destination)
                answer.audio_path = destination.name
                answer.content_type = "audio/mp4"
            else:
                session.add(answer)
                session.flush()
            if answer.counts:
                status = "needs_a_person" if answer.kind == "audio" else "queued"
                session.add(Job(answer_id=answer.id, status=status, attempts=0))
            _set_candidate_time(session, candidate)
        session.commit()
    except Exception:
        session.rollback()
        for path in written:
            path.unlink(missing_ok=True)
        raise


def main() -> None:
    raw = os.environ.get("PACK_ANSWERS_DIR", "")
    answers = Path(raw)
    if not raw or not answers.is_dir():
        raise SystemExit("PACK_ANSWERS_DIR is not a directory")
    from app.db import init_database, open_session

    init_database(os.environ["DATABASE_URL"])
    with open_session() as session:
        seed_pack(session, answers, Path(os.environ["AUDIO_DIR"]))


def _records(answers_dir: Path) -> list[dict]:
    records = []
    for path in sorted(answers_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        transcript = data.get("transcript")
        body = transcript.strip() if isinstance(transcript, str) else ""
        audio_file = data.get("audio_file") or ""
        if not body and not audio_file:
            continue
        role_name = data["role"]
        question_id = data["question_id"]
        if role_name not in ROLE_IDS:
            raise ValueError(f"Role not found: {role_name}")
        if question_id not in QUESTION_IDS:
            raise ValueError(f"Question not found: {question_id}")
        submitted = datetime.fromisoformat(data["submitted_at"])
        if submitted.tzinfo is None:
            submitted = submitted.replace(tzinfo=timezone.utc)
        records.append(
            {
                "answer_id": data["answer_id"],
                "candidate_id": data["candidate_id"],
                "role_id": ROLE_IDS[role_name],
                "question_id": question_id,
                "submitted_at": submitted,
                "body": body,
                "audio_file": audio_file,
            }
        )
    return records


def _candidate(session: Session, record: dict) -> Candidate:
    found = session.scalar(select(Candidate).where(Candidate.pack_id == record["candidate_id"]))
    if found is not None:
        return found
    candidate = Candidate(
        role_id=record["role_id"],
        token_hash=hash_token(secrets.token_hex(32)),
        pack_id=record["candidate_id"],
        created_at=record["submitted_at"],
    )
    session.add(candidate)
    session.flush()
    return candidate


def _next_version(session: Session, candidate_id, question_id: str) -> int:
    current = session.scalars(
        select(Answer.version).where(
            Answer.candidate_id == candidate_id,
            Answer.question_id == question_id,
        )
    ).all()
    return max(current, default=0) + 1


def _counts(session: Session, candidate_id, record: dict) -> bool:
    others = session.scalars(
        select(Answer).where(
            Answer.candidate_id == candidate_id,
            Answer.question_id == record["question_id"],
        )
    ).all()
    latest = record["submitted_at"]
    for other in others:
        if other.created_at > latest:
            return False
    return True


def _clear_older_counting(session: Session, candidate_id, record: dict) -> None:
    others = session.scalars(
        select(Answer).where(
            Answer.candidate_id == candidate_id,
            Answer.question_id == record["question_id"],
            Answer.counts.is_(True),
        )
    ).all()
    for other in others:
        if other.created_at <= record["submitted_at"]:
            other.counts = False
            job = session.scalar(select(Job).where(Job.answer_id == other.id))
            if job is not None and job.score is None:
                session.delete(job)
    session.flush()


def _set_candidate_time(session: Session, candidate: Candidate) -> None:
    times = session.scalars(
        select(Answer.created_at).where(Answer.candidate_id == candidate.id)
    ).all()
    if times:
        candidate.created_at = min(times)


if __name__ == "__main__":
    main()
