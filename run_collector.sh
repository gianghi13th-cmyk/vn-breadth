#!/usr/bin/env bash
# Manual WebSocket run only. Production runs vn-breadth-ws.service instead.
# This launcher intentionally does NOT start legacy REST src/data/collector.py.
set -euo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="$PROJECT_DIR/.venv/bin/python"

if [[ ! -x "$PYTHON" ]]; then
  echo "Missing .venv: install dependencies from requirements.txt first." >&2
  exit 1
fi

if command -v systemctl >/dev/null 2>&1 && \
   systemctl is-active --quiet vn-breadth-ws.service; then
  echo "vn-breadth-ws.service is already active; do not start a second collector." >&2
  exit 2
fi

cd "$PROJECT_DIR"
exec /usr/bin/flock -n /tmp/vn_breadth_ws_manual.lock \
  "$PYTHON" -m src.data.ws_collector
