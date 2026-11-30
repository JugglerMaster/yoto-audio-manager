import argparse
import json
import os
import platform

from yoto_helper.worker import HelperWorker


def _default_worker_id() -> str:
    return os.environ.get("YOTO_WORKER_ID") or f"helper-{platform.node()}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Yoto compute helper")
    parser.add_argument("--nas-url", default=os.environ.get("YOTO_NAS_URL", "http://localhost:8000"), help="NAS base URL")
    parser.add_argument("--token", default=os.environ.get("YOTO_HELPER_TOKEN", ""), help="Helper bearer token")
    parser.add_argument("--worker-id", default=_default_worker_id(), help="Worker ID")
    parser.add_argument("--once", action="store_true", help="Process at most one job")
    parser.add_argument("--mock", action="store_true", help="Do not run Whisper; return mock transcript")
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    parser.add_argument("--model", default=os.environ.get("YOTO_WHISPER_MODEL", "small"), help="Whisper model size (tiny/base/small/medium/large-v3)")
    parser.add_argument("--device", default=os.environ.get("YOTO_WHISPER_DEVICE", "auto"), help="Whisper device: auto/cpu/cuda")
    parser.add_argument("--compute-type", default=os.environ.get("YOTO_WHISPER_COMPUTE_TYPE", "int8"), help="Whisper compute type: int8/float16/etc")
    parser.add_argument("--capabilities", action="store_true", help="Print capabilities and exit")
    args = parser.parse_args()

    worker = HelperWorker(
        args.nas_url,
        token=args.token,
        worker_id=args.worker_id,
        poll_seconds=args.poll_seconds,
        model_size=args.model,
        device=args.device,
        compute_type=args.compute_type,
    )

    if args.capabilities:
        print(json.dumps(worker.capabilities(), indent=2))
        return

    worker.run(once=args.once, mock=args.mock)


if __name__ == "__main__":
    main()
