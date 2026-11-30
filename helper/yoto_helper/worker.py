import os
import tempfile
import time
from pathlib import Path
from typing import Optional

import httpx


def transcribe_file(path: Path, model_size: str = "small") -> dict:
    try:
        from faster_whisper import WhisperModel
    except Exception as e:
        raise RuntimeError(
            "faster-whisper is not installed. Install helper extras or use a mock worker."
        ) from e

    model = WhisperModel(model_size, device="auto", compute_type="int8")
    segments_iter, info = model.transcribe(str(path), word_timestamps=False)
    segments = []
    parts = []
    for seg in segments_iter:
        segments.append({"start": seg.start, "end": seg.end, "text": seg.text.strip()})
        parts.append(seg.text.strip())
    return {
        "text": " ".join(p for p in parts if p),
        "segments": segments,
        "language": getattr(info, "language", None),
        "duration": getattr(info, "duration", None),
        "model": model_size,
    }


class HelperWorker:
    def __init__(self, nas_url: str, token: str = "", worker_id: str = "helper-1", poll_seconds: float = 5.0):
        self.nas_url = nas_url.rstrip("/")
        self.worker_id = worker_id
        self.poll_seconds = poll_seconds
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self.client = httpx.Client(base_url=self.nas_url, headers=headers, timeout=60.0)

    def claim(self) -> Optional[dict]:
        r = self.client.post("/api/jobs/claim", json={"worker_id": self.worker_id, "job_types": ["transcribe"], "lease_seconds": 300})
        r.raise_for_status()
        return r.json().get("job")

    def heartbeat(self, job_id: int, lease_token: str):
        r = self.client.post(f"/api/jobs/{job_id}/heartbeat", json={"lease_token": lease_token, "lease_seconds": 300})
        r.raise_for_status()

    def complete(self, job_id: int, lease_token: str, result: dict):
        r = self.client.post(f"/api/jobs/{job_id}/complete", json={"lease_token": lease_token, "result": result})
        r.raise_for_status()

    def fail(self, job_id: int, lease_token: str, error: str, retryable: bool = True):
        r = self.client.post(f"/api/jobs/{job_id}/fail", json={"lease_token": lease_token, "error": error, "retryable": retryable})
        r.raise_for_status()

    def download_audio(self, job_id: int, lease_token: str, suffix: str = ".audio") -> Path:
        with self.client.stream("GET", f"/api/jobs/{job_id}/audio", params={"lease_token": lease_token}) as r:
            r.raise_for_status()
            fd, name = tempfile.mkstemp(prefix=f"yoto-job-{job_id}-", suffix=suffix)
            path = Path(name)
            with os.fdopen(fd, "wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
        return path

    def process_job(self, job: dict, mock: bool = False) -> None:
        job_id = job["id"]
        lease_token = job["lease_token"]
        payload = job.get("payload") or {}
        audio_name = Path(payload.get("audio_path", "audio")).name
        suffix = Path(audio_name).suffix or ".audio"
        tmp_path: Optional[Path] = None
        try:
            self.heartbeat(job_id, lease_token)
            if mock:
                result = {
                    "text": f"[mock transcript] {audio_name}",
                    "segments": [],
                    "model": "mock",
                    "audio_name": audio_name,
                }
            else:
                tmp_path = self.download_audio(job_id, lease_token, suffix=suffix)
                profile = payload.get("profile", "small")
                model_size = "small"
                if "tiny" in profile: model_size = "tiny"
                elif "base" in profile: model_size = "base"
                elif "medium" in profile: model_size = "medium"
                elif "large" in profile: model_size = "large-v3"
                result = transcribe_file(tmp_path, model_size=model_size)
                result["audio_name"] = audio_name
            self.complete(job_id, lease_token, result)
        except Exception as e:
            try:
                self.fail(job_id, lease_token, str(e), retryable=False)
            except Exception:
                pass
            raise
        finally:
            if tmp_path and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    def run(self, once: bool = False, mock: bool = False) -> None:
        while True:
            job = self.claim()
            if not job:
                if once:
                    return
                time.sleep(self.poll_seconds)
                continue
            self.process_job(job, mock=mock)
            if once:
                return
