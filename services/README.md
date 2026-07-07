# ST3 Services

Reference implementations of the three ST3 components — **file upload, RAG, LLM council** — on
**AWS Bedrock**. Each is a standalone FastAPI app run with `uv`.

| Service | Port | Docs | Spec |
|---|---|---|---|
| [`file-svc`](file-svc/) | 8080 | `/api/v1/docs` | [file-upload](../specs/component-architecture/file-upload/specs.md) |
| [`rag-svc`](rag-svc/) | 8081 | `/docs` | [rag](../specs/component-architecture/rag/specs.md) |
| [`council-svc`](council-svc/) | 8082 | `/docs` | [llm-council](../specs/component-architecture/llm-council/specs.md) |

## Architecture (local/demo)

```
 file-svc  8080 ─► AWS: S3 (blobs) + DynamoDB (file-assets metadata)

                 ┌──────────── AWS Bedrock ─────────────────────────┐
 rag-svc   8081 ─┤ Titan v2 embeddings · Claude Haiku 4.5 (answers) │──► Qdrant :6333
 council   8082 ─┤ Nova Pro · Haiku 4.5 · Sonnet 4.6 · Opus 4.6     │──► DynamoDB (council-decisions)
                 └──────────────────────────────────────────────────┘
```

The services run on the **host** via `uv` (real Bedrock + real S3/DynamoDB). The only local infra
is **Qdrant** (RAG vectors) from `docker compose up -d`.

## Run

See **[`RUNBOOK.md`](RUNBOOK.md)** for the exact per-service commands and the full API reference
(endpoints, headers, body params). One-command path:

```bash
docker compose up -d                 # Qdrant (RAG vectors)
export AWS_ACCESS_KEY_ID=...  AWS_SECRET_ACCESS_KEY=...  AWS_SESSION_TOKEN=...
bash demo.sh start   # start all three   ·   bash demo.sh ingest   ·   bash demo.sh test   ·   bash demo.sh stop
```

## Conventions

- **Python 3.13 · FastAPI · Pydantic v2 · uv.**
- Tenant key `company_id` via `X-Company-Id` (file-svc also accepts `X-Tenant-Id`); rag/council
  also require `X-User-Id` + `X-User-Role`.
- Structured JSON logs; per-request `X-Trace-Id` / `correlation_id`.
- `.env.example` in each service documents its config; copy to `.env` for local overrides.
