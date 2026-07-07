# ST3 — Spencer Trask SDD

Spec-driven design + reference services for the **ST3** platform (Spencer Trask hybrid human-AI
venture operating system). This repository is **spec-first**: `specs/` is the source of truth, and
`services/` implements the three components under this ownership — **file upload, RAG, and the LLM
council** — running on **AWS Bedrock**.

```
spencertrask_sdd/
├── specs/                         # Software Design Documents (source of truth)
│   ├── foundation/                # product · architecture · tech-stack
│   ├── component-architecture/    # per-service specs (uniform template)
│   │   ├── file-upload/specs.md
│   │   ├── rag/specs.md
│   │   └── llm-council/specs.md
│   └── template/                  # the shared component-architecture template
└── services/                      # runnable reference implementations
    ├── file-svc/                  # S3 + DynamoDB file service (FastAPI)
    ├── rag-svc/                   # LiteParse + Titan + Qdrant + Haiku 4.5
    ├── council-svc/               # multi-model council + Opus 4.6 judge
    ├── RUNBOOK.md                 # step-by-step run + API reference
    ├── demo.sh                    # one-command start / ingest / test / stop
    └── docker-compose.yml         # local infra (Qdrant for RAG vectors)
```

## The three services

| Service | Port | What it does | Key tech |
|---|---|---|---|
| **file-svc** | 8080 | Upload / metadata / download; structural tenant isolation | FastAPI · **S3** (blobs) · **DynamoDB** (metadata) |
| **rag-svc** | 8081 | Parse → chunk (naive + semantic) → embed → retrieve → grounded answer | **LiteParse** · **Titan v2** embeddings · **Qdrant** · **Claude Haiku 4.5** |
| **council-svc** | 8082 | Multi-model deliberation → K-threshold + judge verdict; Red-Rectangle escalation | **Nova Pro + Haiku 4.5 + Sonnet 4.6** members · **Opus 4.6** judge (Bedrock) |

All three: **Python 3.13 · FastAPI · Pydantic v2 · uv**, tenant-scoped by `company_id`, structured
JSON logging with a per-request trace id.

## Quickstart

```bash
# 1. local infra (RAG vectors)
cd services && docker compose up -d          # Qdrant :6333

# 2. AWS creds (Bedrock + S3/DynamoDB) in each service's shell
export AWS_ACCESS_KEY_ID=...  AWS_SECRET_ACCESS_KEY=...  AWS_SESSION_TOKEN=...

# 3. run the services (see services/RUNBOOK.md for the exact per-service commands + API params)
bash demo.sh start     # file-svc :8080 · rag-svc :8081 · council-svc :8082
bash demo.sh ingest    # index a business plan into RAG (one-time)
bash demo.sh test      # file upload+download · RAG Q&A · council vote
```

**Full run instructions and the complete API reference (endpoints, headers, body params) live in
[`services/RUNBOOK.md`](services/RUNBOOK.md).** Swagger UIs: `:8080/docs`, `:8081/docs`, `:8082/docs`.

## Specs (source of truth)

Start with [`specs/README.md`](specs/README.md). Foundation specs (`specs/foundation/`) are
authoritative on stack and cross-cutting concerns; each component spec in
`specs/component-architecture/*/specs.md` owns its service's behaviour, API contract, and data
model, and carries an **"implemented (v0.2)"** section kept in lockstep with the code.

---

*Internal / proprietary — Spencer Trask & Company.*
