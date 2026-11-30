import argparse
import json
import platform

from yoto_helper.worker import HelperWorker


def main() -> None:
    parser = argparse.ArgumentParser(description="Yoto compute helper")
    parser.add_argument("--nas-url", default="http://localhost:8000", help="NAS base URL")
    parser.add_argument("--token", default="", help="Helper bearer token")
    parser.add_argument("--worker-id", default=f"helper-{platform.node()}", help="Worker ID")
    parser.add_argument("--once", action="store_true", help="Process at most one job")
    parser.add_argument("--mock", action="store_true", help="Do not run Whisper; return mock transcript")
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    parser.add_argument("--capabilities", action="store_true", help="Print capabilities and exit")
    args = parser.parse_args()

    if args.capabilities:
        print(json.dumps({
            "os": platform.system(),
            "platform": platform.platform(),
            "python": platform.python_version(),
            "profiles": ["mock", "draft-int8-cpu"],
            "nas_url": args.nas_url,
        }, indent=2))
        return

    worker = HelperWorker(args.nas_url, token=args.token, worker_id=args.worker_id, poll_seconds=args.poll_seconds)
    worker.run(once=args.once, mock=args.mock)


if __name__ == "__main__":
    main()
