#!/usr/bin/env bash
# Print the Python interpreter this project uses, in order of preference:
#   1. $PYTHON, if set
#   2. the active conda env, unless it is `base`
#      (create it once with `conda env create -f environment.yml`, then `conda activate hitbase`)
#   3. .venv/bin/python (created by `make setup` when no conda env is active)
cd "$(dirname "$0")/.." || exit 1
if [ -n "${PYTHON:-}" ]; then
  echo "$PYTHON"
elif [ -n "${CONDA_PREFIX:-}" ] && [ "${CONDA_DEFAULT_ENV:-base}" != "base" ]; then
  echo "$CONDA_PREFIX/bin/python"
elif [ "${CONDA_DEFAULT_ENV:-}" = "base" ]; then
  echo "conda 'base' is active. Create the project env once with" \
    "'conda env create -f environment.yml', then run 'conda activate hitbase'" \
    "(or 'conda deactivate' and 'make setup' to use a .venv)." >&2
  exit 1
elif [ -x .venv/bin/python ]; then
  echo "$PWD/.venv/bin/python"
else
  echo "No Python environment. Either run 'conda env create -f environment.yml' and" \
    "'conda activate hitbase', or run 'make setup' to create a .venv for the viewer." >&2
  exit 1
fi
