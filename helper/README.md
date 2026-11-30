# yoto-helper

Opportunistic compute worker for Yoto Audio Manager. Polls NAS for jobs, downloads audio by lease token, transcribes, uploads result.

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[whisper]
```

## Run

```bash
export YOTO_NAS_URL=http://192.168.1.33:8789
export YOTO_HELPER_TOKEN=<HELPER_BEARER_TOKEN>
export YOTO_WORKER_ID=gpu-rig
yoto-helper --model small --device auto --compute-type int8
```

Options: `--once`, `--mock`, `--poll-seconds`, `--model`, `--device`, `--compute-type`, `--capabilities`.

## Notes

- `av>=10,<16` pinned due faster-whisper/pyav incompatibility.
- GPU rig can sleep; leases expire and jobs requeue.
- NAS local compute stays disabled by default; helpers are preferred.
