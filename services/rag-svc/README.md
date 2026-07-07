# rag-svc

Retrieval-augmented generation over documents, on AWS Bedrock.
Spec: [`specs/component-architecture/rag/specs.md`](../../specs/component-architecture/rag/specs.md).

**Pipeline:** LiteParse (local PDF/DOCX parse) → **naive + semantic** chunking → **Titan v2**
embeddings → **Qdrant** (tenant + role scoped) → retrieve → **Claude Haiku 4.5** grounded answer.

## Run
```bash
export AWS_ACCESS_KEY_ID=...  AWS_SECRET_ACCESS_KEY=...  AWS_SESSION_TOKEN=...
uv run uvicorn app.main:app --port 8081        # needs Qdrant on :6333
```
Health: `GET /health`. Docs: `/docs`.

## API  (headers: `X-Company-Id`, `X-User-Id`, `X-User-Role`)
| Method | Path | Body |
|---|---|---|
| POST | `/v1/contents/ingest-file` | multipart: `file` (required), `title`, `document_category` |
| POST | `/v1/contents/ingest` | JSON: `{payload:{title,content,document_category}, metadata:{acl_restricted_roles}}` |
| POST | `/v1/contents/query` | JSON: `{query_string, search_parameters:{max_context_chunks, similarity_threshold}}` |

Query returns: `answer`, `answer_model`, `embedding_model`, retrieved `chunks[]` (score + strategy),
and timings. Full param tables in [`../RUNBOOK.md`](../RUNBOOK.md).

## Config (`.env`)
`QDRANT_URL` (default `http://localhost:6333`), `QDRANT_COLLECTION` (`st3_rag_bedrock`),
`AWS_REGION`. Models/chunking knobs are in `app/config.py`.
