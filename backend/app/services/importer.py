import hashlib
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import text
from sqlmodel import delete

def _probe_duration_mutagen(path: Path) -> Optional[float]:
    try:
        from mutagen import File as MutagenFile
    except Exception:
        return None
    try:
        audio = MutagenFile(path)
        if audio is not None and audio.info is not None and getattr(audio.info, "length", None):
            return float(audio.info.length)
    except Exception:
        return None
    return None
from sqlmodel import Session, select

from app.config import settings
from app.models.take import Take
from app.models.transcript import TranscriptSegment

SUPPORTED_EXTS = {".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".opus"}
VOICE_MEMO_RE = re.compile(r"(?P<dt>\d{4}-\d{2}-\d{2} \d{2}[.\:]\d{2}[.\:]\d{2})")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.digest().hex()


def probe_creation_time(path: Path) -> Optional[datetime]:
    """Read the file's embedded creation/recording time via ffprobe.

    iPhone Voice Memo exports carry a creation_time tag; this is the true
    original recording date and is authoritative for takes imported from the
    UI (whose original filename is lost by the time the temp file is probed).
    """
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_format", str(path)],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        m = re.search(r"TAG:creation_time=(\S+)", out)
        if not m:
            return None
        raw = m.group(1).rstrip("Z").split(".")[0]
        # "2025-08-02T01:19:07" -> UTC
        dt = datetime.strptime(raw, "%Y-%m-%dT%H:%M:%S")
        return dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def parse_recorded_at(path: Path) -> Optional[datetime]:
    # 1) embedded recording date from the file itself (authoritative)
    embedded = probe_creation_time(path)
    if embedded is not None:
        return embedded
    # 2) iPhone Voice Memo filename exports
    m = VOICE_MEMO_RE.search(path.stem)
    if m:
        raw = m.group("dt").replace(".", ":")
        try:
            return datetime.strptime(raw, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    # 3) mtime fallback (last resort)
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    except OSError:
        return None


def probe_duration(path: Path) -> Optional[float]:
    return _probe_duration_mutagen(path)


def import_file(
    session: Session,
    source: Path,
    *,
    copy: bool = True,
    original_filename: Optional[str] = None,
) -> tuple[Take, bool]:
    source = source.resolve()
    if not source.is_file() or source.suffix.lower() not in SUPPORTED_EXTS:
        raise ValueError(f"Unsupported file: {source}")
    display_name = Path(original_filename or source.name).name

    digest = sha256_file(source)
    existing = session.exec(select(Take).where(Take.sha256 == digest)).first()

    if existing:
        # Never drop an uploaded file. Reuse the already stored audio bytes but
        # keep this file's own metadata as a separate, visible take.
        stored_path = existing.source_path
        duplicate_of = existing.id
    else:
        settings.audio_dir.mkdir(parents=True, exist_ok=True)
        dest = settings.audio_dir / f"{digest}{source.suffix.lower()}"
        if copy:
            if not dest.exists():
                shutil.copy2(source, dest)
            stored_path = str(dest)
        else:
            stored_path = str(source)
        duplicate_of = None

    take = Take(
        title=Path(display_name).stem,
        original_filename=display_name,
        source_path=stored_path,
        sha256=digest,
        duplicate_of=duplicate_of,
        size_bytes=source.stat().st_size,
        duration_seconds=probe_duration(source),
        recorded_at=parse_recorded_at(source),
        transcript_status="pending" if duplicate_of is None else "duplicate",
    )
    session.add(take)
    session.commit()
    session.refresh(take)

    # Auto-link the new recording to a story that already exists with the
    # same title, so the Playback tab can play it right away. No selection is
    # needed at import time.
    from app.models.story import Episode
    from app.services.story import add_episode_recording

    episode = session.exec(select(Episode).where(Episode.title == take.title)).first()
    if episode:
        try:
            add_episode_recording(session, episode.id, take.id)
        except ValueError:
            pass  # already linked

    return take, duplicate_of is None


def import_path(session: Session, path: Path, *, recursive: bool = True, copy: bool = True) -> dict:
    path = path.resolve()
    if path.is_file():
        files = [path]
    elif path.is_dir():
        pattern = "**/*" if recursive else "*"
        files = [p for p in path.glob(pattern) if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS]
    else:
        raise FileNotFoundError(path)

    imported, duplicates, errors = [], [], []
    for file in sorted(files):
        try:
            take, is_unique = import_file(session, file, copy=copy)
            imported.append(take.id)
            if not is_unique:
                duplicates.append(take.id)
        except Exception as e:
            errors.append({"file": str(file), "error": str(e)})
    return {
        "scanned": len(files),
        "imported_count": len(imported),
        "duplicate_count": len(duplicates),
        "error_count": len(errors),
        "imported_ids": imported,
        "duplicate_ids": duplicates,
        "errors": errors,
    }


def delete_duplicate_take(session: Session, take_id: int) -> int:
    """Delete only a flagged byte-identical take. Real recordings are protected."""
    take = session.get(Take, take_id)
    if not take:
        raise ValueError("Take not found")
    if take.duplicate_of is None:
        raise ValueError("Only flagged duplicate takes can be deleted here")
    session.exec(delete(TranscriptSegment).where(TranscriptSegment.take_id == take_id))
    has_fts = session.exec(
        text("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'take_transcript_fts'")
    ).first()
    if has_fts:
        session.exec(text("DELETE FROM take_transcript_fts WHERE take_id = :id"), params={"id": take_id})
    session.delete(take)
    session.commit()
    return take_id
