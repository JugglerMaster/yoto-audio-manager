from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

from app.models.take import Take  # noqa: F401
from app.services.importer import import_file, parse_recorded_at


def make_session():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_parse_recorded_at_voice_memo_name(tmp_path: Path):
    p = tmp_path / "2025-03-14 19.42.10.m4a"
    p.write_bytes(b"fake")
    dt = parse_recorded_at(p)
    assert dt is not None
    assert dt.year == 2025 and dt.month == 3 and dt.day == 14


def test_import_file_auto_links_to_matching_episode(tmp_path: Path, monkeypatch):
    from app import config
    from app.models.story import Saga, Episode, EpisodeRecording
    from sqlmodel import select

    audio_dir = tmp_path / "audio"
    monkeypatch.setattr(config.settings, "audio_dir", audio_dir)
    src = tmp_path / "My Recording.m4a"
    src.write_bytes(b"fake")
    session = make_session()
    saga = Saga(title="Saga A")
    session.add(saga)
    session.commit()
    session.refresh(saga)
    episode = Episode(saga_id=saga.id, title="My Recording", order_index=0)
    session.add(episode)
    session.commit()
    session.refresh(episode)

    take, _ = import_file(session, src, copy=True)

    links = session.exec(select(EpisodeRecording)).all()
    assert len(links) == 1
    assert links[0].episode_id == episode.id
    assert links[0].take_id == take.id


def test_import_file_dedupes_by_sha(tmp_path: Path, monkeypatch):
    from app import config

    audio_dir = tmp_path / "audio"
    monkeypatch.setattr(config.settings, "audio_dir", audio_dir)
    src = tmp_path / "clip.m4a"
    src.write_bytes(b"same-bytes")
    session = make_session()
    take1, created1 = import_file(session, src, copy=True)
    take2, created2 = import_file(session, src, copy=True)
    assert created1 is True
    assert created2 is False
    assert take1.id != take2.id
    assert take2.duplicate_of == take1.id
    assert take1.sha256 == take2.sha256
    assert take1.source_path == take2.source_path


def test_probe_creation_time_from_ffprobe_output(monkeypatch, tmp_path: Path):
    import subprocess
    from app.services import importer

    monkeypatch.setattr(
        subprocess, "check_output",
        lambda *a, **k: "TAG:creation_time=2025-08-02T01:19:07.000000Z\n",
    )
    dt = importer.probe_creation_time(tmp_path / "whatever.m4a")
    assert dt is not None
    assert (dt.year, dt.month, dt.day, dt.hour) == (2025, 8, 2, 1)


def test_parse_recorded_at_prefers_embedded_date(monkeypatch, tmp_path: Path):
    import subprocess
    from datetime import datetime, timezone
    from app.services import importer

    monkeypatch.setattr(
        subprocess, "check_output",
        lambda *a, **k: "TAG:creation_time=2025-08-02T01:19:07.000000Z\n",
    )
    # A filename that would decode to a different date must lose to the embedded tag
    p = tmp_path / "2025-03-14 19.42.10.m4a"
    p.write_bytes(b"fake")
    dt = parse_recorded_at(p)
    assert dt is not None
    assert (dt.year, dt.month, dt.day) == (2025, 8, 2)


def test_parse_recorded_at_falls_back_when_file_has_no_tag(monkeypatch, tmp_path: Path):
    import subprocess
    from app.services import importer

    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "")
    p = tmp_path / "2025-03-14 19.42.10.m4a"
    p.write_bytes(b"fake")
    dt = parse_recorded_at(p)
    assert dt is not None
    assert (dt.year, dt.month, dt.day) == (2025, 3, 14)
