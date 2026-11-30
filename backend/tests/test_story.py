from sqlmodel import Session, SQLModel, create_engine

from app.models.story import CanonFact, CanonFactEvent, Episode, Saga, StorySegment  # noqa: F401
from app.models.suggestion import Suggestion  # noqa: F401
from app.models.take import Take  # noqa: F401
from app.services.story import accept_suggestion_as_canon, create_saga, propose_canon_fact, serialize_canon_fact, set_canon_fact_status
from app.services.suggestions import create_suggestion


def make_session() -> Session:
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_canon_fact_provenance_and_history():
    session = make_session()
    saga = create_saga(session, "Bunny Tales")
    take = Take(
        title="t",
        original_filename="t.m4a",
        source_path="/tmp/t.m4a",
        sha256="abc",
        size_bytes=1,
        transcript_status="done",
    )
    session.add(take)
    session.commit()
    session.refresh(take)

    fact = propose_canon_fact(
        session,
        saga.id,
        "Bunny survives wires",
        "The bunny survives the electrical wire.",
        source="mcp",
        source_take_id=take.id,
        rationale="heard in take transcript",
        actor="agent",
    )
    assert fact.status == "proposed"
    assert fact.source_take_id == take.id

    accepted = set_canon_fact_status(session, fact.id, "accepted", actor="human", note="reviewed")
    assert accepted.status == "accepted"
    payload = serialize_canon_fact(session, accepted)
    assert payload["rationale"] == "heard in take transcript"
    assert [e["action"] for e in payload["history"]] == ["proposed", "status_changed"]
    assert payload["history"][-1]["actor"] == "human"
    assert payload["history"][-1]["note"] == "reviewed"


def test_accept_suggestion_as_canon_records_provenance():
    session = make_session()
    saga = create_saga(session, "Saga")
    suggestion = create_suggestion(
        session,
        kind="canon_fact",
        title="Name spelling",
        body="Character is named Bimba.",
        source="mcp",
    )
    fact = accept_suggestion_as_canon(session, suggestion.id, saga.id)
    payload = serialize_canon_fact(session, fact)
    assert fact.status == "accepted"
    assert fact.suggestion_id == suggestion.id
    assert "accepted_from_suggestion" in [e["action"] for e in payload["history"]]
    session.refresh(suggestion)
    assert suggestion.status == "applied"
