import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

PACK_ANSWERS = Path(__file__).resolve().parents[3] / "business-systems-pack" / "answers"

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Answer, Candidate, Job, Submission
from app.seed_pack import seed_pack
from app.tokens import hash_token
from test_claim import prepare

SUBMITTED = datetime(2026, 9, 14, 10, 15, tzinfo=timezone.utc)


def write_answer(directory, name: str, payload: dict) -> None:
    (directory / name).write_text(json.dumps(payload), encoding="utf-8")


def test_a_pack_transcript_is_queued_for_that_candidate(monkeypatch, tmp_path):
    engine = prepare(monkeypatch)
    answers = tmp_path / "answers"
    answers.mkdir()
    write_answer(
        answers,
        "A001.json",
        {
            "answer_id": "A001",
            "candidate_id": "C2041",
            "role": "Backend Engineer",
            "question_id": "Q1",
            "submitted_at": "2026-09-14T10:15:00",
            "transcript": "I shipped the billing export and checked the totals.",
        },
    )

    with Session(engine) as session:
        seed_pack(session, answers, tmp_path / "audio")
        candidate = session.scalar(select(Candidate).where(Candidate.pack_id == "C2041"))
        answer = session.scalar(select(Answer).where(Answer.pack_answer_id == "A001"))
        job = session.get(Job, session.scalar(select(Job.id).where(Job.answer_id == answer.id)))
        submission = session.get(Submission, answer.submission_id)

    assert candidate.role_id == "backend-engineer"
    assert candidate.created_at == SUBMITTED
    assert len(candidate.token_hash) == 64
    assert answer.kind == "text"
    assert answer.body_text == "I shipped the billing export and checked the totals."
    assert answer.counts is True
    assert answer.created_at == SUBMITTED
    assert job.status == "queued"
    assert job.score is None
    assert submission.idempotency_hash == hash_token("A001")
    assert session.scalar(select(func.count()).select_from(Candidate)) == 1


def test_the_later_answer_counts_and_the_earlier_one_has_no_job(monkeypatch, tmp_path):
    engine = prepare(monkeypatch)
    answers = tmp_path / "answers"
    answers.mkdir()
    write_answer(
        answers,
        "Z022.json",
        {
            "answer_id": "A022",
            "candidate_id": "C2052",
            "role": "Sales Executive",
            "question_id": "Q3",
            "submitted_at": "2026-09-18T17:55:00",
            "transcript": "The first recording.",
        },
    )
    write_answer(
        answers,
        "A023.json",
        {
            "answer_id": "A023",
            "candidate_id": "C2052",
            "role": "Sales Executive",
            "question_id": "Q3",
            "submitted_at": "2026-09-18T18:15:00",
            "transcript": "The later recording.",
        },
    )

    with Session(engine) as session:
        seed_pack(session, answers, tmp_path / "audio")
        early = session.scalar(select(Answer).where(Answer.pack_answer_id == "A022"))
        late = session.scalar(select(Answer).where(Answer.pack_answer_id == "A023"))
        early_job = session.scalar(select(Job).where(Job.answer_id == early.id))
        late_job = session.scalar(select(Job).where(Job.answer_id == late.id))

    assert early.version == 1
    assert early.counts is False
    assert early_job is None
    assert late.version == 2
    assert late.counts is True
    assert late.body_text == "The later recording."
    assert late_job.status == "queued"


def test_a_blank_transcript_is_skipped_and_audio_without_one_needs_a_person(monkeypatch, tmp_path):
    engine = prepare(monkeypatch)
    answers = tmp_path / "answers"
    answers.mkdir()
    write_answer(
        answers,
        "A007.json",
        {
            "answer_id": "A007",
            "candidate_id": "C2044",
            "role": "Marketing Coordinator",
            "question_id": "Q2",
            "submitted_at": "2026-09-15T15:33:00",
            "duration_seconds": 0,
            "transcript": "",
        },
    )
    write_answer(
        answers,
        "A008.json",
        {
            "answer_id": "A008",
            "candidate_id": "C2044",
            "role": "Marketing Coordinator",
            "question_id": "Q6",
            "submitted_at": "2026-09-15T19:31:00",
            "transcript": "I learned a specific skill and used it.",
        },
    )
    write_answer(
        answers,
        "A031.json",
        {
            "answer_id": "A031",
            "candidate_id": "C2056",
            "role": "Backend Engineer",
            "question_id": "Q5",
            "submitted_at": "2026-09-19T09:41:00",
            "audio_file": "A031.m4a",
            "transcript": None,
        },
    )
    (answers / "A031.m4a").write_bytes(b"m4a-bytes")

    with Session(engine) as session:
        seed_pack(session, answers, tmp_path / "audio")
        skipped = session.scalar(select(Answer).where(Answer.pack_answer_id == "A007"))
        audio = session.scalar(select(Answer).where(Answer.pack_answer_id == "A031"))
        job = session.scalar(select(Job).where(Job.answer_id == audio.id))
        stored = (tmp_path / "audio" / audio.audio_path).read_bytes()

    assert skipped is None
    assert session.scalar(select(Candidate).where(Candidate.pack_id == "C2044")) is not None
    assert audio.kind == "audio"
    assert audio.body_text is None
    assert audio.content_type == "audio/mp4"
    assert stored == b"m4a-bytes"
    assert job.status == "needs_a_person"
    assert job.score is None


def test_loading_again_leaves_the_stored_score_in_place(monkeypatch, tmp_path):
    engine = prepare(monkeypatch)
    answers = tmp_path / "answers"
    answers.mkdir()
    write_answer(
        answers,
        "A001.json",
        {
            "answer_id": "A001",
            "candidate_id": "C2041",
            "role": "Backend Engineer",
            "question_id": "Q1",
            "submitted_at": "2026-09-14T10:15:00",
            "transcript": "I shipped the billing export and checked the totals.",
        },
    )
    audio = tmp_path / "audio"
    with Session(engine) as session:
        seed_pack(session, answers, audio)
        job = session.scalar(select(Job))
        job.status = "scored"
        job.score = 4
        job.reason = "Kept."
        session.commit()
        seed_pack(session, answers, audio)
        rows = session.scalars(select(Answer).where(Answer.pack_answer_id == "A001")).all()
        stored = session.scalar(select(Job))

    assert len(rows) == 1
    assert stored.status == "scored"
    assert stored.score == 4
    assert stored.reason == "Kept."


def test_a_missing_answers_directory_is_refused(monkeypatch):
    monkeypatch.delenv("PACK_ANSWERS_DIR", raising=False)
    from app.seed_pack import main

    with pytest.raises(SystemExit, match="PACK_ANSWERS_DIR"):
        main()


def test_the_september_answers_load_the_eighteen_candidates(monkeypatch, tmp_path):
    assert PACK_ANSWERS.is_dir()
    engine = prepare(monkeypatch)
    audio = tmp_path / "audio"
    with Session(engine) as session:
        seed_pack(session, PACK_ANSWERS, audio)
        ids = set(session.scalars(select(Candidate.pack_id)).all())
        skipped = session.scalar(select(Answer.id).where(Answer.pack_answer_id == "A007"))
        early = session.scalar(select(Answer).where(Answer.pack_answer_id == "A022"))
        late = session.scalar(select(Answer).where(Answer.pack_answer_id == "A023"))
        early_job = session.scalar(select(Job.id).where(Job.answer_id == early.id))
        audio_jobs = []
        for answer_id in ("A031", "A032", "A033", "A034", "A035"):
            answer = session.scalar(select(Answer).where(Answer.pack_answer_id == answer_id))
            job = session.scalar(select(Job).where(Job.answer_id == answer.id))
            audio_jobs.append((answer, job))
        queued = session.scalars(select(Job).where(Job.status == "queued")).all()

    assert ids == {f"C{number}" for number in range(2041, 2059)}
    assert skipped is None
    assert early.counts is False
    assert early_job is None
    assert late.counts is True
    assert late.version == 2
    for answer, job in audio_jobs:
        assert job.status == "needs_a_person"
        assert job.score is None
        assert (audio / answer.audio_path).is_file()
    assert queued
    assert all(job.score is None for job in queued)
