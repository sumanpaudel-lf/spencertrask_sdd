#!/usr/bin/env bash
# ST3 demo driver — file-svc + rag-svc + council-svc on real AWS Bedrock.
#
#   export AWS_ACCESS_KEY_ID=...  AWS_SECRET_ACCESS_KEY=...  AWS_SESSION_TOKEN=...
#   bash demo.sh start     # launch the 3 services on the host (uv)
#   bash demo.sh ingest    # parse+index the Tearscan business plan into RAG (~3 min)
#   bash demo.sh test      # run the cross-service demo (file + rag Q&A + council vote)
#   bash demo.sh stop
#
# Backing infra expected: Qdrant on :6333 (RAG vectors). file-svc + council use real AWS.
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"
PDF="/home/suman/x-combinator/Tearscan BusinessPlan.docx.pdf"
FILE=http://localhost:8080 ; RAG=http://localhost:8081 ; COUNCIL=http://localhost:8082
J=(-H "Content-Type: application/json")
T=(-H "X-Company-Id: tearscan" -H "X-User-Id: founder" -H "X-User-Role: Executive" -H "X-Correlation-Id: demo")

start() {
  [ -z "${AWS_ACCESS_KEY_ID:-}" ] && { echo "export AWS creds first"; exit 1; }
  echo "starting file-svc :8080 ..."
  ( cd "$ROOT/file-svc"; FUP_S3_BUCKET=st3-file-upload-630766082694 FUP_DYNAMO_TABLE=file-assets \
      FUP_BOOTSTRAP_RESOURCES=true setsid uv run uvicorn file_upload.main:app --port 8080 \
      > /tmp/filesvc-aws.log 2>&1 < /dev/null & )
  echo "starting rag-svc :8081 ..."
  ( cd "$ROOT/rag-svc"; setsid uv run uvicorn app.main:app --port 8081 > /tmp/rag-aws.log 2>&1 < /dev/null & )
  echo "starting council-svc :8082 ..."
  ( cd "$ROOT/council-svc"; setsid uv run uvicorn app.main:app --port 8082 > /tmp/council-aws.log 2>&1 < /dev/null & )
  sleep 12
  for p in 8080/api/v1 8081 8082; do
    base="${p%%/*}"; path="/health"; [[ "$p" == *api/v1* ]] && path="/api/v1/health"
    echo -n "  :$base "; curl -s "http://localhost:$base$path" || echo "(starting)"; echo
  done
  echo "docs: $FILE/docs  |  $RAG/docs  |  $COUNCIL/docs"
}

ingest() {
  echo ">>> RAG ingest: $(basename "$PDF")  (LiteParse -> Titan embeddings -> Qdrant)"
  curl -s "${T[@]}" -F "file=@${PDF};type=application/pdf" -F "title=Tearscan Business Plan" \
    "$RAG/v1/contents/ingest-file" | python3 -m json.tool
}

test_all() {
  echo "############ 1. FILE-SVC (real S3 + DynamoDB) ############"
  printf 'ST3 demo file %s\n' "$(date +%s)" > /tmp/demo_note.txt
  ID=$(curl -s "${T[@]}" -F file=@/tmp/demo_note.txt -F purpose=reports "$FILE/api/v1/files/upload" \
        | python3 -c 'import sys,json;print(json.load(sys.stdin)["asset_id"])')
  echo "  uploaded asset_id=$ID"
  echo -n "  download -> "; curl -s "${T[@]}" "$FILE/api/v1/files/$ID/download"

  echo; echo "############ 2. RAG (LiteParse + Titan + Haiku 4.5) ############"
  curl -s "${T[@]}" "${J[@]}" -X POST "$RAG/v1/contents/query" \
    -d '{"query_string":"What is the Series A raise and Year 5 revenue and operating margin?","search_parameters":{"max_context_chunks":5}}' \
    | python3 -c 'import sys,json;d=json.load(sys.stdin);print("  answer_model:",d["answer_model"]);print("  ANSWER:",d["answer"].replace(chr(10)," "));print("  chunks:",[(c["chunk_strategy"],round(c["similarity_score"],2)) for c in d["chunks"]])'

  echo; echo "############ 3. COUNCIL (Nova + Haiku + Sonnet, Opus 4.6 judge) ############"
  curl -s "${T[@]}" "${J[@]}" -X POST "$COUNCIL/v1/council/vote" -d '{
    "proposal_id":"demo-'$(date +%s)'","reversibility":"type_2",
    "proposal":"Approve an $11.9M Series A for Tearscan given projected $133.5M Year 5 revenue at 35.9% operating margin and an FDA-cleared handheld ocular diagnostics platform."
  }' | python3 -c 'import sys,json;d=json.load(sys.stdin);print("  OUTCOME:",d["outcome"].upper(),"(%d/%d approve)"%(d["consensus"]["agree"],d["consensus"]["n"]));[print("   ",b["display"],"->",b["vote"]) for b in d["ballots"]];print("  JUDGE (%s): %s"%(d["judge"]["display"],d["judge"]["rationale"][:200]))'
}

stop() {
  for pat in 'uvicorn file_upload.main' 'uvicorn app.main:app --port 8081' 'uvicorn app.main:app --port 8082'; do
    pid=$(pgrep -f "$pat" | head -1); [ -n "$pid" ] && kill "$pid" && echo "stopped $pat"
  done
}

case "${1:-test}" in
  start) start ;; ingest) ingest ;; test) test_all ;; stop) stop ;;
  *) echo "usage: bash demo.sh {start|ingest|test|stop}" ;;
esac
