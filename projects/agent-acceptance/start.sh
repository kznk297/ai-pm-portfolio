#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="${TMPDIR:-/tmp}/acceptance-bench"
mkdir -p "$LOG_DIR"
pids=()

healthy() {
  python - "$1" <<'PY'
import sys
import urllib.request
try:
    with urllib.request.urlopen(sys.argv[1], timeout=1) as response:
        raise SystemExit(0 if response.status == 200 else 1)
except Exception:
    raise SystemExit(1)
PY
}

cleanup() {
  trap - EXIT INT TERM
  for pid in "${pids[@]:-}"; do
    if command -v taskkill >/dev/null 2>&1; then
      winpid="$(cat "/proc/$pid/winpid" 2>/dev/null || true)"
      if [[ -n "$winpid" ]]; then
        taskkill //F //T //PID "$winpid" >/dev/null 2>&1 || true
      else
        kill "$pid" 2>/dev/null || true
      fi
    else
      kill "$pid" 2>/dev/null || true
    fi
  done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if healthy "http://127.0.0.1:8021/api/health"; then
  echo "CRM already running: http://127.0.0.1:8021"
else
  (cd "$ROOT/crm" && exec python crm.py >"$LOG_DIR/crm.log" 2>&1) &
  pids+=("$!")
fi

if healthy "http://127.0.0.1:8090/api/health"; then
  echo "Acceptance system already running: http://127.0.0.1:8090"
else
  (cd "$ROOT" && exec python scripts/serve_ui.py >"$LOG_DIR/acceptance.log" 2>&1) &
  pids+=("$!")
fi

for _ in $(seq 1 20); do
  if healthy "http://127.0.0.1:8021/api/health" && healthy "http://127.0.0.1:8090/api/health"; then
    echo "Acceptance system: http://127.0.0.1:8090"
    echo "Ctrl+C stops services started by this script."
    wait
    exit 0
  fi
  sleep 0.5
done

echo "Services did not become healthy within 10 seconds." >&2
echo "Check $LOG_DIR/crm.log and $LOG_DIR/acceptance.log" >&2
exit 1
