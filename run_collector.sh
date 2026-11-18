#!/bin/bash

set -e

PROJECT_DIR="/root/neo-api-project"
PYTHON="$PROJECT_DIR/.venv/bin/python"
LOCK_FILE="/tmp/vn_breadth_collector.lock"

cd "$PROJECT_DIR"

exec /usr/bin/flock -n "$LOCK_FILE" \
    "$PYTHON" src/data/collector.py
