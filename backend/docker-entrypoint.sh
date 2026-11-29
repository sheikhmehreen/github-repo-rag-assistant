#!/bin/sh
set -eu

DATA_DIR="${DATA_DIR:-/data}"

for d in "$DATA_DIR/chroma" "$DATA_DIR/sqlite" "$DATA_DIR/tmp"; do
  mkdir -p "$d" 2>/dev/null || true
  if [ ! -w "$d" ]; then
    echo "FATAL: $d is not writable by uid $(id -u). If /data is a mounted volume, make it writable for that uid (see docs/DEPLOYMENT.md)." >&2
    exit 1
  fi
done

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1 --proxy-headers --no-server-header
