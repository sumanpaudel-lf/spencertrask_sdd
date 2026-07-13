#!/usr/bin/env bash
# maker-svc demo driver: start | health | decompose | stop
# Usage: bash demo.sh {start|health|decompose|stop}   (sources ./.env for AWS creds)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${MAKER_PORT:-8083}"
BASE="http://localhost:${PORT}"
PIDFILE="${HERE}/.maker.pid"

cmd="${1:-}"

case "$cmd" in
  start)
    set -a; . "${HERE}/.env"; set +a
    cd "${HERE}"
    PYTHONPATH="${HERE}" uv run uvicorn app.main:app --host 0.0.0.0 --port "${PORT}" \
      > "${HERE}/maker.log" 2>&1 &
    echo $! > "${PIDFILE}"
    echo "maker-svc starting on ${BASE} (pid $(cat "${PIDFILE}"), logs: maker.log)"
    for _ in $(seq 1 20); do
      if curl -sf "${BASE}/api/v1/health" >/dev/null 2>&1; then echo "up ✔"; exit 0; fi
      sleep 1
    done
    echo "did not come up in time — check maker.log" >&2; exit 1
    ;;

  health)
    curl -s "${BASE}/api/v1/health" | python3 -m json.tool
    ;;

  decompose)
    read -r -d '' BODY <<'JSON' || true
{
  "company": {
    "name": "Tearscan",
    "description": "AI-powered tear-film diagnostics device for early, non-invasive detection of ocular and systemic disease from a single tear sample.",
    "industry": "Medical devices / diagnostics",
    "stage": "seed",
    "goals": ["Reach FDA 510(k) clearance", "Land 3 paid pilot clinics", "Close a $12M Series A"]
  },
  "pitch_deck_text": "Tearscan reads 40+ biomarkers from one tear in 90 seconds. $8B ocular diagnostics TAM. 2 signed LOIs, IP filed. Team: ex-Verily optics lead + ophthalmologist co-founder. Ask: $12M Series A.",
  "config": { "depth": "nano", "validate_tiers": true }
}
JSON
    echo "POST ${BASE}/v1/maker/decompose  (full nano run — ~2 min)…" >&2
    curl -s --max-time 600 -X POST "${BASE}/v1/maker/decompose" \
      -H 'Content-Type: application/json' -H 'X-Company-Id: tearscan' \
      -d "${BODY}" | python3 "${HERE}/scripts/print_graph.py"
    ;;

  stop)
    if [[ -f "${PIDFILE}" ]]; then
      kill "$(cat "${PIDFILE}")" 2>/dev/null || true
      rm -f "${PIDFILE}"
      echo "stopped"
    else
      echo "no pidfile; nothing to stop"
    fi
    ;;

  *)
    echo "usage: bash demo.sh {start|health|decompose|stop}" >&2; exit 2
    ;;
esac
