# ST3 Services — Demo Runbook

Three services (file-upload, RAG, LLM-council) on **real AWS Bedrock** + real S3/DynamoDB,
plus a one-command orchestrator. Every param below is from the live service schemas.

| # | Service | Port | Base path | Backing infra | Health |
|---|---------|------|-----------|---------------|--------|
| 1 | file-svc | 8080 | `/api/v1` | real AWS S3 + DynamoDB | `GET /api/v1/health` |
| 2 | rag-svc | 8081 | `/v1/contents` | Qdrant `:6333` + Bedrock | `GET /health` |
| 3 | council-svc | 8082 | `/v1/council` | real AWS DynamoDB + Bedrock | `GET /health` |
| 4 | demo.sh | — | runs all 3 at once | all of the above | — |

Swagger (form UI, "Try it out"): http://localhost:8080/docs · http://localhost:8081/docs · http://localhost:8082/docs

---

## 0. One-time prep

Backing infra: **Qdrant `:6333`** (RAG vectors only). file-svc and council-svc use **real AWS**
(S3/DynamoDB) — no local store needed.
```bash
curl -s localhost:6333/collections >/dev/null && echo "qdrant UP"
```

AWS creds — put them in a file once, `source` it in every terminal:
```bash
cat > ~/st3-aws.env <<'EOF'
export AWS_ACCESS_KEY_ID="ASIA...."
export AWS_SECRET_ACCESS_KEY="...."
export AWS_SESSION_TOKEN="<CURRENT SESSION TOKEN>"
EOF
```
> ⚠️ The session token **expires**. When calls start returning auth errors, paste a fresh token
> into `~/st3-aws.env` and restart the services.

---

## Service 1 — file-svc  (port 8080)

**Run (its own terminal, foreground):**
```bash
source ~/st3-aws.env
cd ~/spencertrask_specs/services/file-svc
FUP_S3_BUCKET=st3-file-upload-630766082694 FUP_DYNAMO_TABLE=file-assets FUP_BOOTSTRAP_RESOURCES=true \
  uv run uvicorn file_upload.main:app --port 8080
```
Health: `curl -s localhost:8080/api/v1/health` → `{"status":"ok"}`

**Header:** `X-Company-Id: <tenant>` (required). (No user-id / role needed here.)

**Endpoints**
```bash
echo "hello st3" > /tmp/note.txt

# UPLOAD — POST /api/v1/files/upload  (multipart)
ASSET=$(curl -s -H "X-Company-Id: tearscan" \
  -F "file=@/tmp/note.txt" -F "purpose=reports" -F "logical_name=note.txt" \
  http://localhost:8080/api/v1/files/upload | python3 -c 'import sys,json;print(json.load(sys.stdin)["asset_id"])')
echo "asset_id=$ASSET"

# METADATA — GET /api/v1/files/{asset_id}
curl -s -H "X-Company-Id: tearscan" http://localhost:8080/api/v1/files/$ASSET

# DOWNLOAD — GET /api/v1/files/{asset_id}/download  (returns bytes)
curl -s -H "X-Company-Id: tearscan" http://localhost:8080/api/v1/files/$ASSET/download
```
| upload body field | required | notes |
|---|---|---|
| `file` | ✅ | the file (non-empty; allowed MIME incl. pdf, txt, docx, png, jpeg, zip, md) |
| `purpose` | ❌ (default `general`) | logical bucket, lowercase `^[a-z0-9-]+$` |
| `logical_name` | ❌ (defaults to filename) | display name shown in the UI |

---

## Service 2 — rag-svc  (port 8081)

**Run:**
```bash
source ~/st3-aws.env
cd ~/spencertrask_specs/services/rag-svc
uv run uvicorn app.main:app --port 8081
```
Health: `curl -s localhost:8081/health` → `{"status":"healthy","details":{"qdrant":"ok"}}`

**Headers (all required):** `X-Company-Id`, `X-User-Id`, `X-User-Role`
(role ∈ `CompanyAdmin | Executive | TeamLead | Contributor`).
```bash
H=(-H "X-Company-Id: tearscan" -H "X-User-Id: founder" -H "X-User-Role: Executive")
```

**A) Ingest the business plan — POST /v1/contents/ingest-file (multipart).** Run once (~3 min; persists in Qdrant).
```bash
curl -s "${H[@]}" \
  -F "file=@/home/suman/x-combinator/Tearscan BusinessPlan.docx.pdf;type=application/pdf" \
  -F "title=Tearscan Business Plan" \
  http://localhost:8081/v1/contents/ingest-file | python3 -m json.tool
```
| field | required | notes |
|---|---|---|
| `file` | ✅ | PDF/DOCX — parsed locally by LiteParse |
| `title` | ❌ (defaults to filename) | source label on chunks |
| `document_category` | ❌ (default `Category_IV_Develop_Your_Business_Plan`) | `Category_I_…` … `Category_VII_…` |

**B) Query — POST /v1/contents/query (JSON).** Returns Haiku 4.5 answer + chunks + models + timings.
```bash
curl -s "${H[@]}" -H "Content-Type: application/json" -X POST http://localhost:8081/v1/contents/query \
  -d '{"query_string":"What is the Series A raise and Year 5 revenue and operating margin?",
       "search_parameters":{"max_context_chunks":5,"similarity_threshold":0.0}}' | python3 -m json.tool
```
| body field | required | notes |
|---|---|---|
| `query_string` | ✅ | the question |
| `search_parameters.max_context_chunks` | ❌ (default 5) | chunks to retrieve |
| `search_parameters.similarity_threshold` | ❌ (default 0.0) | min score |

**C) (alt) Ingest raw text — POST /v1/contents/ingest (JSON):**
```bash
curl -s "${H[@]}" -H "Content-Type: application/json" -X POST http://localhost:8081/v1/contents/ingest \
  -d '{"payload":{"title":"Note","content":"Series A is $11.9M.","document_category":"Category_IV_Develop_Your_Business_Plan"},
       "metadata":{"acl_restricted_roles":[]}}'
```

---

## Service 3 — council-svc  (port 8082)

**Run:**
```bash
source ~/st3-aws.env
cd ~/spencertrask_specs/services/council-svc
uv run uvicorn app.main:app --port 8082        # real AWS DynamoDB + Bedrock (table auto-created)
```
Health: `curl -s localhost:8082/health` → `{"status":"healthy","details":{"dynamodb":"ok"}}`

**Headers (all required):** `X-Company-Id`, `X-User-Id`, `X-User-Role`.
```bash
H=(-H "X-Company-Id: tearscan" -H "X-User-Id: founder" -H "X-User-Role: Executive" -H "Content-Type: application/json")
```

```bash
# ROSTER — GET /v1/council/roster  (Nova Pro + Haiku 4.5 + Sonnet 4.6; Opus 4.6 judge)
curl -s "${H[@]}" http://localhost:8082/v1/council/roster | python3 -m json.tool

# VOTE — POST /v1/council/vote  (real Bedrock calls; ~15-30s)
curl -s "${H[@]}" -X POST http://localhost:8082/v1/council/vote -d '{
  "proposal_id":"demo-1",
  "reversibility":"type_2",
  "proposal":"Approve an $11.9M Series A for Tearscan given projected $133.5M Year 5 revenue at 35.9% operating margin and an FDA-cleared handheld ocular diagnostics platform.",
  "grounding":["Series A $11.9M; Year 5 Revenue $133.5M; Op. Margin 35.9%; Exit $300-500M."]
}' | python3 -m json.tool

# FETCH a past decision — GET /v1/council/decisions/{proposal_id}
curl -s "${H[@]}" http://localhost:8082/v1/council/decisions/demo-1 | python3 -m json.tool
```
| vote body field | required | notes |
|---|---|---|
| `proposal_id` | ✅ | idempotency key (re-voting the same id returns the stored decision) |
| `proposal` | ✅ | the free-text statement the council evaluates |
| `reversibility` | ❌ (default `type_2`) | `type_1` → **always escalates** to a human, regardless of votes |
| `decision_class` | ❌ (default `decision`) | `decomposition`\|`nano_outcome`\|`decision`\|`publish_gate` |
| `k_threshold` | ❌ (default 2) | approvals needed among 3 members |
| `grounding` | ❌ | array of context strings passed to every member |

---

## Service 4 (shortcut) — run all three at once

```bash
source ~/st3-aws.env
cd ~/spencertrask_specs/services
bash demo.sh start     # launches file-svc + rag-svc + council-svc on the host
bash demo.sh ingest    # one-time: LiteParse+index the Tearscan plan into RAG (~3 min)
bash demo.sh test      # file upload+download · RAG Q&A · council vote (one flow)
bash demo.sh stop      # stop all three
```

---

## The 4 things that will bite you

1. **`source ~/st3-aws.env` in EVERY terminal** before `uv run` — each service reads AWS creds from its own env.
2. **Token expiry** — refresh the `AWS_SESSION_TOKEN` in `~/st3-aws.env` and restart when you see auth errors.
3. **`X-User-Role` must be exactly** `CompanyAdmin` / `Executive` / `TeamLead` / `Contributor` (rag & council).
4. **RAG query needs a prior ingest** — run the ingest step once; it persists in Qdrant, so you don't re-ingest per query.
