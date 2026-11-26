#!/usr/bin/env bash
# Print the Python interpreter this project uses, in order of preference:
#   1. $PYTHON, if set
#   2. the active conda env (e.g. after `conda activate hitbase`), unless it is `base`
#   3. .venv/bin/python (created by `make setup` when no conda env is active)
cd "$(dirname "$0")/.."
if [ -n "${PYTHON:-}" ]; then
  echo "$PYTHON"
elif [ -n "${CONDA_PREFIX:-}" ] && [ "${CONDA_DEFAULT_ENV:-base}" != "base" ]; then
  echo "$CONDA_PREFIX/bin/python"
elif [ "${CONDA_DEFAULT_ENV:-}" = "base" ]; then
  echo "conda 'base' is active. Run 'conda activate hitbase' first." >&2
  exit 1
elif [ -x .venv/bin/python ]; then
  echo "$PWD/.venv/bin/python"
else
  echo "No Python environment. Run 'conda activate hitbase' (or 'make setup' for a .venv)." >&2
  exit 1
fi
