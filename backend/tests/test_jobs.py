from sqlmodel import Session, SQLModel, create_engine

from app.models.job import Job  # noqa
from app.models.take import Take
from app.services.jobs import claim_job, complete_job, enqueue_transcription, heartbeat_job, serialize_job, update_job_progress


def make_session():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def seed_take(session: Session) -> Take:
    take = Take(
        title="t",
        original_filename="t.m4a",
        source_path="/tmp/t.m4a",
        sha256="abc123",
        size_bytes=1,
        transcript_status="pending",
    )
    session.add(take)
    session.commit()
    session.refresh(take)
    return take


def test_enqueue_claim_complete_job():
    session = make_session()
    take = seed_take(session)
    job = enqueue_transcription(session, take.id)
    assert job.status == "pending"

    claimed = claim_job(session, worker_id="worker-1", job_types=["transcribe"], lease_seconds=60)
    assert claimed is not None
    assert claimed["status"] == "leased"
    assert claimed["worker_id"] == "worker-1"
    assert claimed["lease_token"]

    hb = heartbeat_job(session, claimed["id"], lease_token=claimed["lease_token"], lease_seconds=60)
    assert hb["status"] == "running"

    done = complete_job(session, claimed["id"], lease_token=claimed["lease_token"], result={"text": "hello"})
    assert done["status"] == "succeeded"
    session.refresh(take)
    assert take.transcript_status == "done"
    assert take.transcript_text == "hello"


def test_job_progress_logs_and_completion():
    session = make_session()
    take = seed_take(session)
    enqueue_transcription(session, take.id)
    claimed = claim_job(session, worker_id="worker-logs", job_types=["transcribe"], lease_seconds=60)
    assert claimed is not None

    progressed = update_job_progress(session, claimed["id"], claimed["lease_token"], 42, "halfway")
    assert progressed["progress"] == 42
    assert progressed["logs"][-1]["message"] == "halfway"

    clamped = update_job_progress(session, claimed["id"], claimed["lease_token"], 150, "too high")
    assert clamped["progress"] == 100

    done = complete_job(session, claimed["id"], claimed["lease_token"], result={"text": "done"})
    assert done["progress"] == 100
    assert done["logs"][-1]["message"] == "completed"

    try:
        update_job_progress(session, claimed["id"], "wrong-token", 10, "nope")
    except ValueError as exc:
        assert "Invalid job lease" in str(exc)
    else:
        raise AssertionError("invalid lease should be rejected")
