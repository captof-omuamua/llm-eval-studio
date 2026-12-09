#!/usr/bin/env bash
# Start backend (127.0.0.1:8000) and frontend (127.0.0.1:3000) together.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
(cd "$ROOT/backend" && uv run evalstudio serve) &
BACK=$!
trap 'kill $BACK 2>/dev/null || true' EXIT INT TERM
cd "$ROOT/frontend"
[ -d node_modules ] || npm install
npm run dev
