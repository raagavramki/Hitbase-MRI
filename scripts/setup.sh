#!/usr/bin/env bash
# One-time setup on macOS / Linux: Python env for the API, frontend packages, PACS images.
set -euo pipefail
cd "$(dirname "$0")/.."

say()  { printf '\033[1m%s\033[0m\n' "$*"; }
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

# First Python >= 3.10 on PATH; only used when neither a conda env nor uv is available.
pick_python() {
  local c
  for c in python3.11 python3; do
    if command -v "$c" >/dev/null 2>&1 \
      && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      echo "$c"
      return 0
    fi
  done
  return 1
}

say "1/3 Python environment"
if [ -n "${CONDA_PREFIX:-}" ] && [ "${CONDA_DEFAULT_ENV:-base}" != "base" ]; then
  # Active conda env (`conda env create -f environment.yml`, then `conda activate hitbase`):
  # add the API/tools packages to it.
  echo "Using conda env '$CONDA_DEFAULT_ENV' ($CONDA_PREFIX)"
  "$CONDA_PREFIX/bin/python" -m pip install -q -r api/requirements.txt -r tools/requirements.txt
elif [ "${CONDA_DEFAULT_ENV:-}" = "base" ]; then
  fail "conda 'base' is active. Create the project env once with 'conda env create -f environment.yml', then run 'conda activate hitbase' (or 'conda deactivate' to use a .venv)."
elif command -v uv >/dev/null 2>&1; then
  echo "No conda env active: creating .venv (Python 3.11)"
  [ -x .venv/bin/python ] || uv venv -q --python 3.11 .venv
  uv pip install -q --python .venv/bin/python -r api/requirements.txt -r tools/requirements.txt
elif PYBIN=$(pick_python); then
  echo "No conda env active and uv not found: creating .venv with $PYBIN ($("$PYBIN" -V 2>&1))"
  [ -x .venv/bin/python ] || "$PYBIN" -m venv .venv
  .venv/bin/pip install -q -r api/requirements.txt -r tools/requirements.txt
else
  fail "No Python >= 3.10 found. Install uv (brew install uv) and re-run, or create the conda env: conda env create -f environment.yml"
fi
PY=$(scripts/python.sh)
"$PY" -c "import fastapi, highdicom, sqlalchemy, aiosqlite" \
  || fail "Python packages did not install correctly."
echo "Python: $PY"

say "2/3 Frontend packages (frontend/node_modules)"
command -v npm >/dev/null 2>&1 || fail "Node.js not found. Install it (brew install node)."
(cd frontend && npm ci --no-audit --no-fund --loglevel=error)

say "3/3 PACS image (Orthanc with built-in OHIF)"
if ! docker info >/dev/null 2>&1 && command -v orb >/dev/null 2>&1; then orb start; fi
if docker info >/dev/null 2>&1; then
  (cd pacs-bridge && docker compose pull -q)
else
  echo "Docker is not running; images will be pulled on the first 'make start'."
fi

mkdir -p data dicom_cache
say "Setup complete. Next: make start"
