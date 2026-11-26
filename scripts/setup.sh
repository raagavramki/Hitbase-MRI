#!/usr/bin/env bash
# One-time setup on macOS / Linux: Python env for the API, frontend packages, PACS images.
set -euo pipefail
cd "$(dirname "$0")/.."

say()  { printf '\033[1m%s\033[0m\n' "$*"; }
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

say "1/3 Python environment (.venv, Python 3.11)"
# The API pins fastapi 0.104 / pydantic 2.5 / highdicom 0.22, which need Python 3.11.
if command -v uv >/dev/null 2>&1; then
  [ -x .venv/bin/python ] || uv venv -q --python 3.11 .venv
  uv pip install -q --python .venv/bin/python -r api/requirements.txt -r tools/requirements.txt
elif command -v python3.11 >/dev/null 2>&1; then
  [ -x .venv/bin/python ] || python3.11 -m venv .venv
  .venv/bin/pip install -q -r api/requirements.txt -r tools/requirements.txt
else
  fail "Python 3.11 not found. Install uv (brew install uv) and re-run."
fi
.venv/bin/python -c "import fastapi, highdicom, sqlalchemy, aiosqlite" \
  || fail "Python packages did not install correctly."

say "2/3 Frontend packages (frontend/node_modules)"
command -v npm >/dev/null 2>&1 || fail "Node.js not found. Install it (brew install node)."
(cd frontend && npm ci --no-audit --no-fund --loglevel=error)

say "3/3 PACS images (Orthanc + nginx)"
if ! docker info >/dev/null 2>&1 && command -v orb >/dev/null 2>&1; then orb start; fi
if docker info >/dev/null 2>&1; then
  (cd pacs-bridge && docker compose pull -q)
else
  echo "Docker is not running; images will be pulled on the first 'make start'."
fi

mkdir -p data dicom_cache
say "Setup complete. Next: make start"
