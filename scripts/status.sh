#!/usr/bin/env bash
# Check that every service answers.
set -uo pipefail

check() {  # name, url
  if curl -sf -o /dev/null --max-time 3 "$2"; then
    printf '  %-28s up    %s\n' "$1" "$2"
  else
    printf '  %-28s DOWN  %s\n' "$1" "$2"
  fi
}

docker info >/dev/null 2>&1 && echo "  Docker                       up" || echo "  Docker                       DOWN"
check "Orthanc"                     http://localhost:8042/system
check "OHIF v3 (built into Orthanc)" http://localhost:8042/ohif/
check "DICOMweb CORS proxy"         http://localhost:8080/dicom-web/studies
check "API"                         http://localhost:8000/health
check "Custom viewer"               http://localhost:5173

studies=$(curl -sf --max-time 3 http://localhost:8042/studies 2>/dev/null \
  | python3 -c "import sys, json; print(len(json.load(sys.stdin)))" 2>/dev/null)
[ -n "${studies:-}" ] && echo "  Studies in Orthanc: $studies"
exit 0
