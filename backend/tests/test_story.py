import pytest
from app.models.story import CanonFact, CanonFactEvent, Episode, Saga, StorySegment  # noqa: F401
from app.models.suggestion import Suggestion  # noqa: F401
from app.models.take import Take
from app.services.story import (
    accept_suggestion_as_canon,
    create_saga,
    propose_canon_fact,
    serialize_canon_fact,
    set_canon_fact_status,
)
from app.services.suggestions import create_suggestion
from sqlmodel import Session, SQLModel, create_engine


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
    from app.services.story import (
        add_story_segment,
        create_episode,
        list_episodes,
        list_story_segments,
        move_episode_to_saga,
    )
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


def test_update_episode_rename_summary_status():
    from app.services.story import create_episode, update_episode
    session = make_session()
    saga = create_saga(session, "Saga")
    ep = create_episode(session, saga.id, "Old title", 0, summary="")

    updated = update_episode(session, ep.id, title="New title", summary="brief", status="planned")
    assert updated.title == "New title"
    assert updated.summary == "brief"
    assert updated.status == "planned"

    # empty title and invalid status are rejected
    with pytest.raises(ValueError):
        update_episode(session, ep.id, title="   ")
    with pytest.raises(ValueError):
        update_episode(session, ep.id, status="banana")

    # empty title rolls back (title unchanged)
    from app.services.story import list_episodes
    eps = list_episodes(session, saga.id)
    assert eps[0].title == "New title"


def test_update_episode_missing_episode():
    from app.services.story import update_episode
    session = make_session()
    with pytest.raises(ValueError):
        update_episode(session, 9999, title="x")


def test_update_episode_move_still_consistent():
    from app.services.story import create_episode, update_episode
    session = make_session()
    saga_a = create_saga(session, "A")
    saga_b = create_saga(session, "B")
    ep = create_episode(session, saga_a.id, "Ep", 0)

    # explicit order_index honored; appending after the last sibling otherwise
    moved = update_episode(session, ep.id, saga_id=saga_b.id)
    assert moved.saga_id == saga_b.id
    assert moved.order_index == 0
    moved2 = update_episode(session, ep.id, saga_id=saga_b.id, order_index=7)
    assert moved2.order_index == 7

    # bad target saga is rejected
    with pytest.raises(ValueError):
        update_episode(session, ep.id, saga_id=9999)


def test_delete_episode_cascades_segments_and_keeps_canon():
    from app.services.story import (
        add_story_segment,
        create_episode,
        delete_episode,
        list_canon_facts,
        list_story_segments,
    )
    session = make_session()
    saga = create_saga(session, "Saga")
    fact = propose_canon_fact(session, saga.id, "Fact", "the fact", actor="human")
    ep = create_episode(session, saga.id, "Story", 0)
    add_story_segment(session, ep.id, "seg1")
    add_story_segment(session, ep.id, "seg2")

    result = delete_episode(session, ep.id)
    assert result["episode_id"] == ep.id
    assert result["segments_deleted"] == 2

    # segments are gone, canon fact is kept
    assert list_story_segments(session, ep.id) == []
    kept = [c for c in list_canon_facts(session, saga.id)]
    assert [c.id for c in kept] == [fact.id]

    # deleting a missing episode raises
    with pytest.raises(ValueError):
        delete_episode(session, 9999)
