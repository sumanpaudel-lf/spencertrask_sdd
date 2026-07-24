#!/usr/bin/env bash
# ST3 Orchestrator demo — boots the whole stack and runs the end-to-end venture pipeline.
#
#   source ~/st3-aws.env            # AWS creds (Bedrock + S3 + DynamoDB)
#   bash demo.sh start              # boot file(8080) rag(8081) council(8082) maker(8083) orch(8084)
#   bash demo.sh health
#   bash demo.sh run                # full pipeline against the Tearscan deck -> stage trace
#   bash demo.sh stop
#
# Backing infra: Qdrant on :6333 (docker compose up -d in ../). file/council use real AWS.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DECK="${DECK:-/home/suman/spencertrask_specs/Tearscan BusinessPlan.docx.pdf}"
FILE=http://localhost:8080
ORCH=http://localhost:8084
T=(-H "X-Company-Id: tearscan" -H "X-User-Id: founder" -H "X-User-Role: Executive" -H "X-Correlation-Id: demo")

start() {
  [ -z "${AWS_ACCESS_KEY_ID:-}" ] && { echo "source ~/st3-aws.env first"; exit 1; }
  echo "file-svc :8080";    ( cd "$ROOT/file-svc"; FUP_S3_BUCKET=st3-file-upload-630766082694 FUP_DYNAMO_TABLE=file-assets \
      FUP_BOOTSTRAP_RESOURCES=true setsid uv run uvicorn file_upload.main:app --port 8080 > /tmp/filesvc.log 2>&1 < /dev/null & )
  echo "rag-svc :8081";     ( cd "$ROOT/rag-svc"; setsid uv run uvicorn app.main:app --port 8081 > /tmp/rag.log 2>&1 < /dev/null & )
  echo "council-svc :8082"; ( cd "$ROOT/council-svc"; setsid uv run uvicorn app.main:app --port 8082 > /tmp/council.log 2>&1 < /dev/null & )
  echo "maker-svc :8083";   ( cd "$ROOT/maker-svc"; PYTHONPATH="$ROOT/maker-svc" setsid uv run uvicorn app.main:app --port 8083 > /tmp/maker.log 2>&1 < /dev/null & )
  echo "orchestrator :8084";( cd "$ROOT/orchestrator-svc"; setsid uv run uvicorn app.main:app --port 8084 > /tmp/orch.log 2>&1 < /dev/null & )
  echo "waiting 22s (council creates its DynamoDB table on first boot)"; sleep 22; health
}

health() {
  echo -n "file    : "; curl -s --max-time 4 localhost:8080/api/v1/health || echo FAIL; echo
  echo -n "rag     : "; curl -s --max-time 4 localhost:8081/health || echo FAIL; echo
  echo -n "council : "; curl -s --max-time 4 localhost:8082/health || echo FAIL; echo
  echo -n "maker   : "; curl -s --max-time 4 localhost:8083/api/v1/health >/dev/null && echo OK || echo FAIL
  echo -n "orch    : "; curl -s --max-time 4 localhost:8084/health || echo FAIL; echo
}

run() {
  echo ">>> step 1: an upstream service uploads the deck to file-svc"
  ASSET=$(curl -s "${T[@]}" -F "file=@${DECK};type=application/pdf" -F "purpose=reports" \
    "$FILE/api/v1/files/upload" | python3 -c 'import sys,json;print(json.load(sys.stdin)["asset_id"])')
  echo "    deck stored as asset_id=$ASSET"
  echo ">>> step 2: orchestrator runs the pipeline from a JSON body (file -> rag -> maker -> council)"
  echo ">>> this takes ~2-3 min (deck ingest + decomposition). please wait ..."
  curl -s -X POST "$ORCH/v1/pipeline/run" "${T[@]}" -H "Content-Type: application/json" -d "{
    \"company\": {
      \"name\": \"Tearscan\",
      \"description\": \"FDA-cleared handheld ocular diagnostics platform for rapid dry-eye and tear-film analysis at point of care\",
      \"industry\": \"medical devices / diagnostics\",
      \"stage\": \"series-a\",
      \"goals\": [\"Close an 11.9M USD Series A\", \"scale manufacturing\", \"expand to 500 clinics\"]
    },
    \"options\": {
      \"depth\": \"mini\",
      \"reversibility\": \"type_2\",
      \"pitch_deck_asset_id\": \"$ASSET\"
    }
  }" -o /tmp/pipeline_result.json
  python3 -c "
import json
d=json.load(open('/tmp/pipeline_result.json'))
print('='*70)
print('  PIPELINE:', d['company'], '| FINAL OUTCOME:', d['final_outcome'].upper(), '| total', round(d['total_ms']/1000,1),'s')
print('='*70)
for s in d['stages']:
    print(f\"[{s['status'].upper():7}] {s['name']:16} {s['duration_ms']:>7}ms  {s['summary']}\")
cd=d.get('council_decision') or {}
if cd:
    con=cd.get('consensus',{}); j=cd.get('judge',{})
    print('-'*70)
    for b in cd.get('ballots',[]): print('  ', b['display'],'['+b['vendor']+']:', b['vote'].upper(),'(conf',str(b['confidence'])+')')
    print('  JUDGE:', j.get('rationale','')[:240])
"
}

case "${1:-run}" in
  start) start ;; health) health ;; run) run ;;
  stop) pkill -f "uvicorn (app.main|file_upload.main)"; echo stopped ;;
  *) echo "usage: bash demo.sh {start|health|run|stop}" ;;
esac
