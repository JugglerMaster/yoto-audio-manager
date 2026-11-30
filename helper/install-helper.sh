#!/usr/bin/env bash
# Install yoto-helper as a systemd service. Run with sudo on the helper machine.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${YOTO_HELPER_PREFIX:-/opt/yoto-helper}"
SERVICE_USER="${YOTO_HELPER_USER:-yoto}"
ENV_FILE="/etc/yoto-helper.env"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo/root" >&2
  exit 1
fi

if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /usr/sbin/nologin "$SERVICE_USER"
fi

install -d -o "$SERVICE_USER" -g "$SERVICE_USER" "$PREFIX"
install -d -o "$SERVICE_USER" -g "$SERVICE_USER" "$PREFIX/.cache/huggingface"
python3 -m venv "$PREFIX/.venv"
"$PREFIX/.venv/bin/pip" install --upgrade pip
"$PREFIX/.venv/bin/pip" install -e "$SCRIPT_DIR[whisper]"
chown -R "$SERVICE_USER":"$SERVICE_USER" "$PREFIX"

if [[ ! -f "$ENV_FILE" ]]; then
  cat > "$ENV_FILE" <<EOF
YOTO_NAS_URL=http://192.168.1.33:8789
YOTO_HELPER_TOKEN=change-me-helper
YOTO_WORKER_ID=$(hostname)-helper
YOTO_WHISPER_MODEL=small
YOTO_WHISPER_DEVICE=auto
YOTO_WHISPER_COMPUTE_TYPE=int8
EOF
  chmod 600 "$ENV_FILE"
  echo "Created $ENV_FILE - edit it before starting the service."
fi

sed -e "s|__PREFIX__|$PREFIX|g" -e "s|__USER__|$SERVICE_USER|g" \
  "$SCRIPT_DIR/systemd/yoto-helper.service" > /etc/systemd/system/yoto-helper.service
systemctl daemon-reload

echo "Installed yoto-helper.service. Next:"
echo "  sudo nano $ENV_FILE"
echo "  sudo systemctl enable --now yoto-helper.service"
echo "  sudo journalctl -u yoto-helper.service -f"
