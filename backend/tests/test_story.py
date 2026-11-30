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


def test_move_episode_to_saga():
    from app.services.story import create_episode, add_story_segment, list_episodes, list_story_segments, move_episode_to_saga
    session = make_session()
    saga_a = create_saga(session, "Saga A")
    saga_b = create_saga(session, "Saga B")
    ep = create_episode(session, saga_a.id, "Story 1", 0)
    seg = add_story_segment(session, ep.id, "intro")
    ep2 = create_episode(session, saga_a.id, "Story 2", 1)

    moved = move_episode_to_saga(session, ep.id, saga_b.id)
    assert moved.saga_id == saga_b.id
    assert moved.order_index == 0  # nothing in saga B yet: appends to position 0

    saga_b_episodes = list_episodes(session, saga_b.id)
    assert [e.id for e in saga_b_episodes] == [ep.id]
    saga_a_episodes = list_episodes(session, saga_a.id)
    assert [e.id for e in saga_a_episodes] == [ep2.id]

    # segments follow the episode
    assert [s.id for s in list_story_segments(session, ep.id)] == [seg.id]

    # explicit target order_index is honored
    moved2 = move_episode_to_saga(session, ep2.id, saga_b.id, order_index=7)
    assert moved2.order_index == 7

    # same-saga no-op is idempotent
    same = move_episode_to_saga(session, ep.id, saga_b.id)
    assert same.saga_id == saga_b.id
    assert same.order_index == 0

    # unknown episode/saga raise
    import pytest
    with pytest.raises(ValueError):
        move_episode_to_saga(session, 9999, saga_b.id)
    with pytest.raises(ValueError):
        move_episode_to_saga(session, ep.id, 9999)
