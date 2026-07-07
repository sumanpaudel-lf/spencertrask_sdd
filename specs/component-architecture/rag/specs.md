# RAG Service — `rag-svc`

> **Component-architecture spec.** Follows the uniform service template (`specs/template/component-architecture-template.md`).
> **Supersedes:** the former `multi-tenant-rag-pipeline.md` (folded in + reconciled to the canonical stack).
> **Owner:** Suman / Leapfrog.
> **Reads:** `specs/foundation/01-architecture-spec.md` §5 (multi-tenancy), §9 (single Document DB + native vector search), `02-tech-stack-spec.md` §4–5 (stores + AI runtime), `specs/claude/claude.md` §2–3.
> **ST3 mapping:** the 944-Library / Blockbuster Service semantic-retrieval pattern + continuous RAG over operational content.
>
> **Markers:** `[RECONCILE-NN]` = real conflict, human decision (leave `// TODO(RECONCILE-NN)`). `[OPEN-NN]` = undecided design point.

---

## name

`rag-service` (a.k.a. `rag`, `rag-svc`).

---

## overview

rag-svc ingests, indexes, partitions, and semantically retrieves unstructured context for ST3, scoped strictly by tenant and role. It runs as a **downstream internal service**: edge authentication is owned upstream; rag-svc trusts identity headers passed through the internal mesh and never authenticates end users. Two independent paths: an **asynchronous ingestion** path (validate → enqueue → parse/chunk/embed → write) and a **synchronous retrieval** path (embed query → scoped vector search → packed, cited context). Vectorization and lookup are abstracted from the target LLM, so providers can be swapped without changing downstream workflows.

---

## implemented (v0.2 — real Bedrock, demo build)

The running implementation in `services/rag-svc/` (host + real AWS) is:
- **Parsing:** **LiteParse** (`run-llama/liteparse`) — local OSS PDF/DOCX parser, no API key; PDF→markdown preserving tables/headings.
- **Chunking:** **both naive and semantic**. Naive = fixed word-window (220 words, 40 overlap). Semantic = paragraph grouping by Titan-embedding cosine similarity (threshold 0.55, ≤300 words/chunk). Every chunk is tagged with its `chunk_strategy` in the payload.
- **Embeddings:** **Amazon Titan Text v2** (`amazon.titan-embed-text-v2:0`, 1024-dim) via Bedrock.
- **Vector store:** Qdrant collection `st3_rag_bedrock`, tenant+role scoped filter (`company_id` + `acl_roles`).
- **Answer synthesis:** **Claude Haiku 4.5** (`us.anthropic.claude-haiku-4-5-20251001-v1:0`) via Bedrock Converse, grounded on retrieved chunks.
- **Endpoints:** `POST /v1/contents/ingest-file` (multipart → LiteParse → chunk → embed → index), `POST /v1/contents/ingest` (text block), `POST /v1/contents/query` → `{ answer, answer_model, embedding_model, num_chunks, retrieval_ms, answer_ms, chunks:[{chunk_id, similarity_score, chunk_strategy, source_title, text_content}] }`.
- Verified e2e on `Tearscan BusinessPlan.docx.pdf`: 346 chunks indexed; query returned the correct grounded answer ($11.9M Series A, $133.5M Y5 revenue, 35.9% margin) with cited chunks.

Deferred/prod: async SQS ingestion worker (demo ingest is synchronous); Document-DB native vectors (see `[RECONCILE-VDB]`); Cohere rerank.

---

## functional-requirement

*What this service must do technically. **No side effects to another component's architecture:** rag-svc reads source blobs only via file-svc events/pre-signed URLs, owns only its own vector + chunk store, and returns context to callers — it never writes another service's data and never mutates source files.*

| ID | Requirement | Source |
|----|-------------|--------|
| FR-RAG-01 | Synchronous ingestion API: validate + enqueue (non-blocking, returns `202`) | REQ-RAG-021 |
| FR-RAG-02 | Async worker pipeline: parse → parent/child chunk → embed → upsert | REQ-RAG-021 |
| FR-RAG-03 | Synchronous retrieval API: embed query → scoped vector search → packed context | REQ-RAG-022 |
| FR-RAG-04 | **Deny-by-default** tenant + role scoping enforced **at the vector-store query tier**, not in app post-filtering | REQ-RAG-002 |
| FR-RAG-05 | Bind tenant/role/user **only** from trusted headers; ignore any tenant params in the body | REQ-RAG-004 |
| FR-RAG-06 | Propagate `X-Correlation-ID` end-to-end (request → queue → worker → store → logs → response) | REQ-RAG-003 |
| FR-RAG-07 | PII scrubbing + prompt-injection defense **before** enqueue | REQ-RAG-041/042 |
| FR-RAG-08 | Context packing: merge matched chunks with adjacent `parent_context`; attach verifiable citations | REQ-RAG-043 |
| FR-RAG-09 | Ingest from file-svc `file.uploaded` events (coach-source, intake corpora) as well as direct text blocks | SEAM-03 |
| FR-RAG-10 | `[OPTIONAL/Phase 3]` Rerank top-25 → top-5 | REQ-RAG-044 |

---

## non-functional-requirement

### scaling
- **NFR-RAG-01** Retrieval latency **< 250 ms P95** under peak concurrent load (vector query only).
- **NFR-RAG-02** Embedding latency **< 120 ms** (Bedrock Titan v2).
- **NFR-RAG-03** Ingestion is non-blocking — `202` returned before worker processing; heavy parse/embed decoupled onto Fargate workers so retrieval availability survives bulk-upload spikes.

### security
- Absolute tenant data isolation: no cross-tenant leakage at the store layer. Header-over-body trust (FR-RAG-05). Guardrails redact PII and reject injection markers before any content is embedded or stored.

### reliability
- **NFR-RAG-04** SQS DLQ isolation for poison messages; FIFO ordering on ingestion.
- **NFR-RAG-05** Groundedness ≥ **0.92** precision before public release (continuous eval gate).

---

## product-context

Complete requirement bounding:
- **944 / Blockbuster Library retrieval** — semantic lookup over the reference library for MAKER/decision support (per-tenant + supertenant corpora).
- **Continuous RAG over operational content** (spec 05) — memory profiles, coach corpora, venture docs become retrievable as they land.
- **Coach source ingestion** — coach PDFs/transcripts uploaded via file-svc → `file.uploaded` → rag ingestion (SEAM-03).
- **Venture onboarding** — intake artifacts parsed by DocWeaver feed retrievable context for simulation.
- **Consumers:** MAKER / llm-council (grounding for decisions), Coaching layer, Module agents, MARC.AI — all call the retrieval API; none touch the vector store directly.
- **Out of scope:** end-user auth / edge security (upstream), the orchestrator/UI that calls rag-svc, identity issuance.

---

## diagram

```mermaid
flowchart LR
    Mesh[Internal mesh<br/>X-Company-Id / X-User-Id / X-User-Role / X-Correlation-ID]

    subgraph rag-svc
        Ingest[Ingestion API<br/>FastAPI]
        Guard[Guardrails<br/>PII + injection]
        Q[(SQS FIFO + DLQ)]
        Workers[Fargate Workers<br/>parse / chunk / embed / upsert]
        Retrieve[Retrieval API<br/>FastAPI]
    end

    Bedrock[Bedrock Titan v2<br/>embeddings]
    VDB[(Document DB<br/>native vector search<br/>per-tenant scoped)]

    Mesh -->|async ingest| Ingest --> Guard --> Q --> Workers
    Workers --> Bedrock
    Workers --> VDB
    Mesh -->|sync query| Retrieve --> Bedrock
    Retrieve --> VDB
    FileEvt[(file.uploaded — SQS)] --> Ingest
```

---

## architecture

| Component | Runtime | Responsibility |
|---|---|---|
| **Ingestion API** (entry point, async) | FastAPI on ECS Fargate | Header guard → validate schema → guardrails → enqueue → `202 {job_id, correlation_id}` |
| **Guardrails** | in-process | PII redaction + injection rejection **before** enqueue |
| **Ingestion Queue** | **SQS FIFO** (+ DLQ) | Buffers ingestion jobs; ordering + poison isolation |
| **Workers** | ECS Fargate (**Python**) | Parse, parent/child chunk, embed via Bedrock, upsert points with tenant/role payload |
| **Retrieval API** (entry point, sync) | FastAPI on ECS Fargate | Embed query → build scoped vector query → pack + cite → `200` |
| **Vector store** | **Qdrant** (local/dev) → Document DB native vectors (prod target) | Single shared collection; isolation by mandatory server-side `company_id` + `acl_roles` payload filter |
| **Embedding** | Amazon Bedrock — `amazon.titan-embed-text-v2` | Query + chunk embeddings; dimension `[OPEN-DIM]` |
| **Rerank** | Cohere Rerank (Phase 3) | top-25 → top-5 |

> **[RECONCILE-LANG] — RESOLVED:** Python 3.13 + FastAPI (canon claude.md §2, 02 §2). The former NestJS/TypeScript design is dropped.
> **[RECONCILE-VDB] — RESOLVED (local):** **Qdrant** for local/dev — there is no managed Document-DB vector search available locally. Production target remains the Document DB's native vector search per 01 §9; the `VectorStore` adapter interface (see code-interface-contract) isolates this so the engine can be swapped without touching callers. Record an ADR when promoting to prod.
> `[OPEN-DIM]` `titan-embed-text-v2` outputs 256/512/**1024**(default) — the collection's vector dimension MUST equal the embedder output exactly or upserts fail. Pin a dimension (likely 1024).

---

## api-contract

*How other services interact with rag-svc.* Required headers on both endpoints: `X-Company-Id`, `X-User-Id`, `X-User-Role`, `X-Correlation-ID`. Missing/empty mandatory header → **400**, dropped at the controller.

### inbound

**Ingest — `POST /v1/contents/ingest`** → `202`
```json
// request
{ "source_type": "text_block",
  "payload": { "title": "...", "content": "...", "document_category": "Category_I_Selection_Of_Product_Service" },
  "metadata": { "workspace_id": "ws-992812", "acl_restricted_roles": ["Executive","TeamLead"] } }
// response
{ "status": "queued", "job_id": "job-...", "correlation_id": "tx-...", "estimated_processing_duration_ms": 15 }
```

**Query — `POST /v1/contents/query`** → `200`
```json
// request
{ "query_string": "What is our current market size strategy?",
  "search_parameters": { "max_context_chunks": 5, "similarity_threshold": 0.75 },
  "context_overrides": { "active_workspace_id": "ws-992812" } }
// response
{ "retrieval_status": "success", "correlation_id": "tx-...",
  "results": [ { "chunk_id": "chk-...", "similarity_score": 0.884,
    "document_category": "Category_I_...", "text_content": "...",
    "provenance": { "source_title": "...", "workspace_id": "ws-992812" } } ] }
```

### events / inbound async
| event-type | message | message-destination |
|---|---|---|
| consumes `file.uploaded` | `{company_id, file_id, purpose, mime, sha256}` | rag ingestion (fetch via file-svc pre-signed GET) |

### outbound dependencies
- **Bedrock** (embeddings, rerank), **Document DB** (vector + chunk store), **file-svc** (pre-signed GET for source bytes), **SQS** (ingestion queue).

---

## multitenancy-model

- **Model:** logical partitioning within a single shared vector store; isolation by **strict server-side payload filtering on every query** (FR-RAG-04), never per-tenant collections, never app post-filtering.
- **Mandatory filter** (resolved from headers only): `company_id` match **AND** `acl_roles` any-match against the requester's role.
- **Indexed payload keys:** `company_id`, `workspace_id`, `document_category`, `acl_roles`, `timestamp`.
- **Roles:** `["CompanyAdmin","Executive","TeamLead","Contributor"]`.
- **Categories** (Entrepreneur Manual BSI, Modules I–VII): `Category_I_Selection_Of_Product_Service` … `Category_VII_Continuing_Growth_Health`.

> `[OPEN-ROLE]` Role-privilege expansion: a `CompanyAdmin` querying a point with `acl_roles=["Executive","TeamLead"]` won't match a single-role any-match. Decide: (a) expand active role to its subordinate set, or (b) require stored points to include all privileged roles. `// TODO(OPEN-ROLE)`
> `[OPEN-WS]` `active_workspace_id` is sent but absent from the mandatory filter. Decide hard filter (deny-by-default argues yes) vs provenance-only. `// TODO(OPEN-WS)`

---

## code-interface-contract

*What to build. Python 3.13 + Pydantic v2.*

```python
class TenantContext(BaseModel):
    company_id: str; user_id: str
    user_role: Literal["CompanyAdmin","Executive","TeamLead","Contributor"]
    correlation_id: str

DocumentCategory = Literal[
    "Category_I_Selection_Of_Product_Service", "Category_II_Management_Personnel_Dev",
    "Category_III_Develop_Products_Services", "Category_IV_Develop_Your_Business_Plan",
    "Category_V_Attract_Your_Capital", "Category_VI_Rapid_Market_Penetration",
    "Category_VII_Continuing_Growth_Health"]

class IngestRequest(BaseModel):
    source_type: Literal["text_block","file_ref"]
    payload: IngestPayload          # title, content, document_category
    metadata: IngestMetadata        # workspace_id, acl_restricted_roles

class Chunk(BaseModel):             # one point in the vector store
    id: str                        # UUIDv4
    vector: list[float]            # dimension per [OPEN-DIM]
    company_id: str; workspace_id: str; document_category: DocumentCategory
    acl_roles: list[str]; text_content: str; parent_context: str; timestamp: int

class QueryRequest(BaseModel):
    query_string: str
    search_parameters: SearchParams # max_context_chunks, similarity_threshold
    context_overrides: ContextOverrides | None

class RagService(Protocol):
    async def ingest(self, ctx: TenantContext, req: IngestRequest) -> IngestAck: ...
    async def query(self, ctx: TenantContext, req: QueryRequest) -> QueryResult: ...

class Embedder(Protocol):           # Bedrock Titan v2
    async def embed(self, text: str) -> list[float]: ...

class VectorStore(Protocol):        # Document DB native vector search
    async def upsert(self, chunk: Chunk) -> None: ...
    async def search(self, ctx: TenantContext, vector: list[float],
                     limit: int, score_threshold: float,
                     workspace_id: str | None) -> list[Chunk]: ...   # applies mandatory scoped filter
```

---

## implementation-details

*How to do it.*
1. **Ingest:** extract headers (400 if missing) → bind trusted context, **ignore body tenant params** (FR-RAG-05) → run guardrails (PII redaction + injection check) → push sanitized payload to SQS FIFO → return `202` with `job_id`/`correlation_id` before processing.
2. **Worker:** read FIFO → parse → parent/child chunk (child for retrieval, parent window for packing) → embed each child via Bedrock → upsert points carrying `company_id`/`workspace_id`/`acl_roles`/`document_category`/`timestamp`.
3. **Query:** extract headers → embed `query_string` → build the **mandatory scoped vector query** (filter resolved server-side: `company_id` must-match + `acl_roles` any-match; `limit`=`max_context_chunks`; `score_threshold`=`similarity_threshold`) → return payloads with provenance → propagate `X-Correlation-ID`.
4. **Guardrails:** redact credit-card / US-SSN / token-key patterns; reject on injection markers ("ignore previous instructions", "system prompt override").
5. **Context packing:** merge matched child chunks with adjacent `parent_context`; attach citations (source title + workspace).

---

## logging-pattern

Default structured-JSON fields on every line: `company_id`, `correlation_id`, `service: "rag-svc"`, `operation`, `duration_ms`, plus retrieval `records_retrieved_count`. **PII/PHI restriction:** never log raw `content`/`query_string` or chunk text — log lengths, hashes, and counts only; redaction happens before logging.

- **info** — job queued, worker upsert complete, query completed (count + latency).
- **warn** — guardrail refusal (injection/PII), empty result set, similarity below threshold, queue depth growing.
- **error** — embed/Bedrock failure, vector-store unavailable, dimension mismatch on upsert, DLQ deposit.

---

## project-folder-structure

```
rag-svc/
├── app/
│   ├── main.py                       # FastAPI app + routers
│   ├── config.py
│   ├── api/
│   │   ├── ingest.py                 # POST /v1/contents/ingest — header guard, 202
│   │   └── query.py                  # POST /v1/contents/query — sync retrieval
│   ├── core/
│   │   ├── trusted_context.py        # FR-RAG-04/05 header binding
│   │   ├── correlation.py            # FR-RAG-06
│   │   └── guardrails.py             # FR-RAG-07 PII + injection
│   ├── services/
│   │   ├── rag_service.py            # ingest/query orchestration
│   │   ├── chunker.py                # parent/child chunking
│   │   └── packer.py                 # context packing + citations
│   ├── adapters/
│   │   ├── embedder_bedrock.py       # Titan v2
│   │   ├── vector_store.py           # Document DB native vector search + scoped filter
│   │   ├── sqs_publisher.py          # FIFO enqueue
│   │   └── file_client.py            # pre-signed GET from file-svc
│   ├── workers/
│   │   └── ingest_worker.py          # SQS consumer → parse/chunk/embed/upsert
│   └── models/
│       └── schemas.py
├── tests/                            # incl. isolation proof (cross-tenant → empty)
├── Dockerfile
├── pyproject.toml                    # uv-managed
└── README.md
```

---

## deployment-steps

*Cross-file: stack = `02-tech-stack-spec.md`; isolation/cross-cutting = `01-architecture-spec.md` §5/§9.*
1. Provision the Document DB collection + vector index + payload indexes (`company_id`, `workspace_id`, `document_category`, `acl_roles`, `timestamp`); pin the vector dimension `[OPEN-DIM]`.
2. Provision SQS FIFO ingestion queue + DLQ.
3. Grant Bedrock invoke (Titan v2; Cohere Rerank Phase 3).
4. Build + sign image (cosign) → ECR → deploy Ingestion API, Retrieval API, and Worker services to ECS Fargate; health checks.
5. Subscribe ingestion to file-svc `file.uploaded` (SEAM-03). Local dev: Docker Compose with the Document DB + SQS emulation + a Bedrock stub.
6. **Phase gates:** P1 — calls lacking `X-Company-Id` rejected at entry; trace IDs in logs. P2 — altering tenant/role payload yields **empty** results (isolation proof). P3 — <250 ms retrieval at peak; groundedness ≥0.92.

---

## error-handling-retries

| Failure | Behavior |
|---|---|
| Missing/empty mandatory header | 400 at controller; no enqueue (WARN) |
| Guardrail violation (injection) | Reject ingest; raise guardrail error; block (WARN) |
| Bedrock embed failure | Retry w/ backoff; on exhaustion fail the job → DLQ (ingest) or 503 (query) |
| Vector-store unavailable | Retry w/ backoff; query returns 503; ingest message requeues |
| Dimension mismatch on upsert | Fail fast; ERROR; do not silently truncate — surfaces `[OPEN-DIM]` misconfig |
| Poison ingestion message | DLQ (FIFO) after max receives; redrive supported |
| Empty / below-threshold results | Return empty `results[]` with `200` (not an error) |
| Cross-tenant query attempt | Returns zero results by construction (scoped filter); this is the isolation guarantee |

**Acceptance gate:** cross-tenant query returns **zero** results (Phase-2 isolation proof); body tenant/role ignored; correlation id echoed unchanged in response + all logs; PII redacted before storage; injection markers blocked.
