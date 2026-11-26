#!/usr/bin/env bash
# Start the PACS (Orthanc + built-in OHIF), the FastAPI backend and the React viewer.
# Logs and PIDs go to .run/. Set NO_OPEN=1 to skip opening the browser.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .run

wait_for() {  # url, name, seconds
  for _ in $(seq 1 "$3"); do curl -sf -o /dev/null "$1" && return 0; sleep 1; done
  echo "ERROR: $2 did not come up ($1). See .run/*.log" >&2; exit 1
}
port_busy() { lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1; }

PY=$(scripts/python.sh) || exit 1
"$PY" -c "import fastapi, sqlalchemy, aiosqlite, highdicom" 2>/dev/null \
  || { echo "API packages missing in $PY. Run 'make setup' first." >&2; exit 1; }
[ -d frontend/node_modules ] || { echo "Run 'make setup' first." >&2; exit 1; }
echo "Python: $PY"

# 1. Docker (start OrbStack if it is installed and not running)
if ! docker info >/dev/null 2>&1; then
  command -v orb >/dev/null 2>&1 && orb start || { echo "Start Docker / OrbStack first." >&2; exit 1; }
  for _ in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 1; done
fi

# 2. PACS
(cd pacs-bridge && docker compose up -d --quiet-pull 2>&1 | grep -v "^ *$" || true)
wait_for http://localhost:8042/system "Orthanc" 60

# 3. API
if port_busy 8000; then
  echo "API: port 8000 already in use, assuming it is running."
else
  (
    cd api
    nohup "$PY" -m uvicorn main:app --port 8000 > ../.run/api.log 2>&1 &
    echo $! > ../.run/api.pid
  )
fi
wait_for http://localhost:8000/health "API" 60

# 4. Viewer
if port_busy 5173; then
  echo "Viewer: port 5173 already in use, assuming it is running."
else
  (
    cd frontend
    nohup npx vite --port 5173 --strictPort > ../.run/frontend.log 2>&1 &
    echo $! > ../.run/frontend.pid
  )
fi
wait_for http://localhost:5173 "Viewer" 60

cat <<EOF

Running:
  Custom viewer (React)   http://localhost:5173
  Patient picker -> OHIF  http://localhost:8000/static/index.html
  OHIF v3 (2D/MPR/3D)     http://localhost:8042/ohif/
  Orthanc admin           http://localhost:8042/ui/app/
  API docs                http://localhost:8000/docs

Stop with: make stop     Logs: make logs
EOF
[ "${NO_OPEN:-0}" = "1" ] || open http://localhost:5173 2>/dev/null || true
