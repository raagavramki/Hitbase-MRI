#!/usr/bin/env bash
# Stop the viewer, the API and the PACS containers. Orthanc data is kept in pacs-bridge/orthanc-db/.
set -uo pipefail
cd "$(dirname "$0")/.."

stop_pid() {  # name, pidfile, fallback pattern
  if [ -f "$2" ] && kill "$(cat "$2")" 2>/dev/null; then
    echo "Stopped $1"
  elif pkill -f "$3" 2>/dev/null; then
    echo "Stopped $1"
  fi
  rm -f "$2"
}
stop_pid "viewer" .run/frontend.pid "vite --port 5173"
stop_pid "API"    .run/api.pid      "uvicorn main:app --port 8000"

if docker info >/dev/null 2>&1; then
  (cd pacs-bridge && docker compose stop 2>&1 | grep -v "^ *$" || true)
fi
echo "All stopped."
