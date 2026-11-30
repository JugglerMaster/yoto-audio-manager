import os
import tempfile
import time
from pathlib import Path
from typing import Optional

import httpx


_MODEL_CACHE: dict[tuple[str, str, str], object] = {}


def transcribe_file(path: Path, model_size: str = "small", device: str = "auto", compute_type: str = "int8") -> dict:
    try:
        from faster_whisper import WhisperModel
    except Exception as e:
        raise RuntimeError(
            "faster-whisper is not installed. Install with: pip install 'yoto-helper[whisper]'"
        ) from e

    key = (model_size, device, compute_type)
    model = _MODEL_CACHE.get(key)
    if model is None:
        model = WhisperModel(model_size, device=device, compute_type=compute_type)
        _MODEL_CACHE[key] = model

    segments_iter, info = model.transcribe(str(path), word_timestamps=False)
    segments = []
    parts = []
    for seg in segments_iter:
        text = (seg.text or "").strip()
        if not text:
            continue
        segments.append({"start": seg.start, "end": seg.end, "text": text})
        parts.append(text)
    return {
        "text": " ".join(parts),
        "segments": segments,
        "language": getattr(info, "language", None),
        "duration": getattr(info, "duration", None),
        "model": model_size,
        "device": device,
        "compute_type": compute_type,
    }


class HelperWorker:
    def __init__(
        self,
        nas_url: str,
        token: str = "",
        worker_id: str = "helper-1",
        poll_seconds: float = 5.0,
        model_size: str = "small",
        device: str = "auto",
        compute_type: str = "int8",
    ):
        self.nas_url = nas_url.rstrip("/")
        self.worker_id = worker_id
        self.poll_seconds = poll_seconds
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self.client = httpx.Client(base_url=self.nas_url, headers=headers, timeout=120.0)

    def claim(self) -> Optional[dict]:
        r = self.client.post("/api/jobs/claim", json={
            "worker_id": self.worker_id,
            "job_types": ["transcribe"],
            "lease_seconds": 300,
            "capabilities": self.capabilities(),
        })
        r.raise_for_status()
        return r.json().get("job")

    def heartbeat(self, job_id: int, lease_token: str):
        r = self.client.post(f"/api/jobs/{job_id}/heartbeat", json={"lease_token": lease_token, "lease_seconds": 300})
        r.raise_for_status()

    def progress(self, job_id: int, lease_token: str, value: float, message: str = "") -> None:
        r = self.client.post(f"/api/jobs/{job_id}/progress", json={
            "lease_token": lease_token,
            "progress": value,
            "message": message,
        })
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

    def capabilities(self) -> dict:
        caps = {
            "worker_id": self.worker_id,
            "os": os.name,
            "platform": __import__("platform").platform(),
            "python": __import__("platform").python_version(),
            "profiles": ["mock", "draft-int8-cpu"],
            "model": self.model_size,
            "device": self.device,
            "compute_type": self.compute_type,
            "faster_whisper": False,
            "progress": True,
        }
        try:
            import faster_whisper  # noqa: F401
            caps["faster_whisper"] = True
        except Exception:
            pass
        return caps

    def process_job(self, job: dict, mock: bool = False) -> None:
        job_id = job["id"]
        lease_token = job["lease_token"]
        payload = job.get("payload") or {}
        audio_name = Path(payload.get("audio_path", "audio")).name
        suffix = Path(audio_name).suffix or ".audio"
        tmp_path: Optional[Path] = None
        try:
            self.heartbeat(job_id, lease_token)
            self.progress(job_id, lease_token, 5, "claimed")
            if mock:
                result = {
                    "text": f"[mock transcript] {audio_name}",
                    "segments": [],
                    "model": "mock",
                    "audio_name": audio_name,
                }
                self.progress(job_id, lease_token, 100, "mock transcript ready")
            else:
                self.progress(job_id, lease_token, 20, "downloading audio")
                tmp_path = self.download_audio(job_id, lease_token, suffix=suffix)
                self.progress(job_id, lease_token, 40, "audio downloaded")
                profile = payload.get("profile", "")
                model_size = self.model_size
                if "tiny" in profile: model_size = "tiny"
                elif "base" in profile: model_size = "base"
                elif "small" in profile: model_size = "small"
                elif "medium" in profile: model_size = "medium"
                elif "large" in profile: model_size = "large-v3"
                self.progress(job_id, lease_token, 50, f"transcribing with {model_size}/{self.device}/{self.compute_type}")
                result = transcribe_file(tmp_path, model_size=model_size, device=self.device, compute_type=self.compute_type)
                result["audio_name"] = audio_name
                self.progress(job_id, lease_token, 90, "transcription complete")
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
