# File Upload Service — `file-svc`

> **Component-architecture spec.** Follows the uniform service template (`specs/template/component-architecture-template.md`).
> **This spec is the source of truth and matches the implementation in `services/file-svc/` 1:1.**
> **Design lineage:** ported from the proven presigned-URL trial (`spencertrask-sdd-test/file-upload-service`), then the public API was made **intent-based** — storage mechanics (S3/DynamoDB, URL signing) are internal to the service and never appear in the API surface.
> **Owner:** Suman / Leapfrog.
> **Reads:** `specs/foundation/01-architecture-spec.md` §8.5 (encryption), §9 (data), `02-tech-stack-spec.md` §4 (S3) / §7 (infra), `specs/claude/claude.md` §2–3.
> **PRD source:** §2.1.1 (intake artifacts), §4.6.6.4 (MARC.AI deliverables), §2.2 (tenant isolation), §7.4 (security).

---

## name

`file-svc` (package `file_upload`).

---

## overview

file-svc is ST3's file store. A caller **uploads a file** and later **downloads it** or reads its
metadata — nothing else. The API is deliberately small and intent-based: it does not expose how or
where bytes are stored. Internally, blob bytes live in **S3** (`{tenant_id}/{purpose}/{asset_id}/{logical_name}`)
and metadata lives in **DynamoDB** (`PK=tenant_id`, `SK=asset_id`). Tenant isolation is **structural**:
tenant is the partition key and the S3 prefix, so a wrong-tenant request misses (`404`) rather than
leaks. Errors are RFC 9457 `application/problem+json`; every request carries an `X-Trace-Id`.

---

## functional-requirement

*What this service must do technically. **No side effects to another component's architecture:** file-svc writes only its own S3 prefix + DynamoDB table; it never calls or mutates another service.*

| ID | Requirement | Source |
|----|-------------|--------|
| FR-FILE-01 | Upload a file in one call (`multipart/form-data`); the service stores the bytes and records metadata | new |
| FR-FILE-02 | Read asset metadata by `asset_id`, tenant-scoped | new |
| FR-FILE-03 | Download the stored bytes by `asset_id`, tenant-scoped | new |
| FR-FILE-04 | MIME allow-list per the configured set; reject executables | §7.4 |
| FR-FILE-05 | Enforce a max upload size; reject empty (0-byte) uploads | §7.4 |
| FR-FILE-06 | Reject `logical_name` containing path separators / traversal (`/ \ ..`) | §7.4 |
| FR-FILE-07 | **Structural tenant isolation** — every read/write keyed by `tenant_id`; cross-tenant access returns `404` | §2.2 |
| FR-FILE-08 | Optional admin temp-key gate (`X-Admin-Key`) on all `/files` endpoints when configured; `/health` stays open | new |
| FR-FILE-09 | RFC 9457 problem+json errors; per-request `X-Trace-Id` | new |

**Deferred (vs ST3 spec 08, not in this build):** virus scan/quarantine, per-tenant KMS, versioning,
soft-delete, legal hold, retention, off-ramp sha256 manifest, JWT/Cognito auth.

---

## non-functional-requirement

### scaling
- Stateless FastAPI on **ECS Fargate** behind an ALB; scale by task count. DynamoDB on-demand;
  S3 scales natively. Upload bytes stream through the API (bounded by the size cap, default 50 MB).

### security
- Structural tenant isolation (partition key + S3 prefix). MIME allow-list (no executables),
  size cap, path-traversal guard. IAM task role scoped to exactly one bucket + one table. Admin
  temp-key gate (constant-time compare) until full JWT auth lands. S3 SSE, public access blocked.

### reliability
- Health endpoint `/api/v1/health` for ALB liveness. Idempotent bootstrap of bucket/table for
  local/dev. DynamoDB PITR + deletion protection and S3 versioning enabled via infra (prod).

---

## product-context

Every ST3 surface that produces or consumes files is a consumer of file-svc:
- **Venture onboarding / intake** (§2.1.1) — deck / plan / etc. under `purpose=intake`.
- **MARC.AI deliverables** (§4.6.6.4) — generated DOCX/PDF.
- **Module II StarGrade** — candidate résumés.
- **Coaching layer** — coach source corpora → consumed by RAG.
- **Out of scope:** parsing/extraction (DocWeaver 07), embedding/retrieval (RAG). file-svc stores
  and serves bytes; it does not interpret them.

---

## diagram

```mermaid
flowchart LR
    Client[Founders / Team / Agents / other services]
    subgraph file-svc [FastAPI on ECS Fargate]
        Router[router: /api/v1/files]
        Service[service: validation + orchestration]
        Storage[storage: S3 adapter]
        Repo[repository: DynamoDB adapter]
    end
    Client -->|"POST /files/upload (multipart)"| Router
    Client -->|"GET /files/{id}"| Router
    Client -->|"GET /files/{id}/download"| Router
    Router --> Service
    Service --> Storage --> S3[(S3 bucket<br/>{tenant}/{purpose}/{asset}/{name})]
    Service --> Repo --> DDB[(DynamoDB file-assets<br/>PK=tenant_id, SK=asset_id)]
```

---

## architecture

| Component | Responsibility |
|---|---|
| **router** | HTTP surface: `POST /api/v1/files/upload`, `GET /api/v1/files/{asset_id}`, `GET /api/v1/files/{asset_id}/download`, `GET /api/v1/health`. Admin-key dependency on `/files/*`. |
| **service** | The only place with business logic + storage orchestration: validate (purpose/name/mime/size), mint `asset_id` (ULID), put to S3, record in DynamoDB, fetch on download. |
| **storage** (S3) | `object_key`, `put_object`, `get_object` (byte stream), `ensure_bucket`. Internal only. |
| **repository** (DynamoDB) | `create`, `get` (both tenant-scoped), `ensure_table`. |
| **deps** | DI: settings, service singleton, `get_tenant_id` (X-Tenant-Id), `verify_admin_key`. |
| **exceptions / observability / config / models / schemas** | RFC 9457 mapper; JSON logs + `X-Trace-Id` middleware; `FUP_`-prefixed settings; `Asset` domain model; request/response schemas. |

### storage layout
```
s3://{bucket}/{tenant_id}/{purpose}/{asset_id}/{logical_name}
DynamoDB {table}: item { tenant_id(PK), asset_id(SK), purpose, logical_name, mime, size, s3_key, status, etag, created_at, updated_at }
```

---

## api-contract

*How other services / clients interact with file-svc.* Base path **`/api/v1`**. All `/files/*`
require header **`X-Tenant-Id`** (carries `company_id`, RECONCILE-01). When `FUP_ADMIN_KEY` is set,
also require **`X-Admin-Key`**. Responses on error are `application/problem+json` (RFC 9457).

### `POST /api/v1/files/upload` — upload  → `201`
Content-Type: `multipart/form-data`

| Body field | Required | Type | Notes |
|---|---|---|---|
| `file` | **yes** | file | the bytes; must be non-empty and an allowed MIME |
| `purpose` | no (default `general`) | string | logical bucket, `^[a-z0-9-]{1,64}$` (e.g. `reports`, `intake`) |
| `logical_name` | no (default = uploaded filename) | string | display name shown/renamable in the UI; no `/ \ ..` |

Response body (`AssetRead`):
```json  
{
  "asset_id": "01KWD...", "tenant_id": "acme-corp", "purpose": "reports",
  "logical_name": "suman.txt", "mime": "text/plain", "status": "uploaded",
  "size_bytes": 29, "created_at": "2026-07-01T04:17:10Z", "updated_at": "2026-07-01T04:17:10Z"
}
```

### `GET /api/v1/files/{asset_id}` — metadata → `200` `AssetRead`

### `GET /api/v1/files/{asset_id}/download` — bytes → `200`
Streams the file; `Content-Type: <asset.mime>`, `Content-Disposition: attachment; filename="<logical_name>"`.

### `GET /api/v1/health` → `200 {"status":"ok"}` (open; no headers)

**No presigned/confirm endpoints** — URL signing (if used) is an internal storage detail, never in the contract.

---

## multitenancy-model

- **Isolation key:** `tenant_id` (= `company_id`, RECONCILE-01) — the DynamoDB **partition key** and
  the S3 **prefix**.
- Every repository call takes `tenant_id`; there is no un-scoped query. A request for tenant A that
  names tenant B's `asset_id` is a key miss → `404`, never a cross-tenant read (ADR-0001).
- IAM task role scoped to one bucket + one table.

---

## code-interface-contract

*Python 3.12+ · FastAPI · Pydantic v2 · boto3.*

```python
Purpose = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[a-z0-9\-]+$")]
LogicalName = Annotated[str, Field(min_length=1, max_length=255)]

class AssetStatus(StrEnum):
    uploaded = "uploaded"

class Asset(BaseModel):                      # DynamoDB item mapping
    tenant_id: str; asset_id: str; purpose: str; logical_name: str
    mime: str; size: int; s3_key: str; status: AssetStatus
    etag: str | None; created_at: str; updated_at: str

class AssetRead(BaseModel):                  # API response
    asset_id: str; tenant_id: str; purpose: str; logical_name: str
    mime: str; status: AssetStatus; size_bytes: int | None
    created_at: datetime; updated_at: datetime

class FileService:                           # the only business-logic surface
    def upload(self, tenant_id, purpose, logical_name, mime, data: bytes) -> AssetRead: ...
    def get(self, tenant_id, asset_id) -> AssetRead: ...
    def download(self, tenant_id, asset_id) -> tuple[Asset, StoredObject]: ...

class S3Storage:                             # internal
    def object_key(tenant_id, purpose, asset_id, logical_name) -> str: ...
    def put_object(key, data, mime) -> ObjectHead: ...
    def get_object(key) -> StoredObject: ...   # byte stream + content_type + size

class AssetRepository:                        # internal, always tenant-scoped
    def create(*, tenant_id, asset_id, purpose, logical_name, mime, size, s3_key, etag) -> Asset: ...
    def get(*, tenant_id, asset_id) -> Asset | None: ...
```

---

## implementation-details

1. **Upload:** read the multipart file → validate `purpose` (regex), `logical_name` (no traversal),
   `mime` (allow-list), size (>0, ≤ cap) → mint `asset_id` (ULID) → `S3Storage.put_object` →
   `AssetRepository.create` → return `AssetRead`. `logical_name`/`mime` default from the upload.
2. **Metadata:** tenant-scoped `repository.get`; `404` if missing.
3. **Download:** tenant-scoped `repository.get` → `S3Storage.get_object` → stream bytes back
   (`StreamingResponse`). The S3 object is never exposed to the client.
4. **Config** (`FUP_` prefix): `s3_bucket`, `dynamo_table`, optional `s3_endpoint_url` /
   `dynamo_endpoint_url` + creds (local MinIO / dynamodb-local; unset → real AWS via task role),
   `bootstrap_resources` (create bucket+table on startup for local), `admin_key`, `max_upload_bytes`,
   `allowed_mimes`.

---

## logging-pattern

Structured JSON via the request middleware. Every access log line: `timestamp`, `level`,
`request_id` (= `X-Trace-Id`, echoed on the response), `method`, `path`, `status`, `latency_ms`,
`tenant_id`. **PII/PHI restriction:** never log file bytes or full object contents; `logical_name`
is business metadata. App code logs via `get_logger`, never `print`.

- **info** — request completed (method/path/status/latency).
- **warn** — admin-key gate open (startup, when unset).
- **error** — S3/DynamoDB failures surface as RFC 9457 responses.

---

## project-folder-structure

```
file-svc/
├── src/file_upload/
│   ├── config.py          # FUP_ settings
│   ├── schemas.py         # Purpose, LogicalName, AssetStatus, AssetRead
│   ├── models.py          # Asset (DynamoDB item mapping)
│   ├── storage.py         # S3 adapter (put/get/ensure_bucket)
│   ├── repository.py      # DynamoDB adapter (create/get/ensure_table), tenant-scoped
│   ├── service.py         # upload/get/download + validation (business logic)
│   ├── deps.py            # DI: settings, service, tenant, admin-key
│   ├── router.py          # /api/v1/files + /download
│   ├── exceptions.py      # RFC 9457 problem+json
│   ├── observability.py   # JSON logs + X-Trace-Id middleware
│   └── main.py            # app wiring, exception handlers, /api/v1/health, bootstrap
├── tests/
├── Dockerfile             # python:3.12-slim + uv; runs uvicorn on :8000
├── pyproject.toml
└── README.md
```

---

## deployment-steps

*Cross-file: stack = `02-tech-stack-spec.md`; cross-cutting security = `01-architecture-spec.md` §8.*
1. Provision (infra): S3 bucket (SSE, block-public-access, versioning, TLS-only policy, lifecycle),
   DynamoDB `file-assets` (PK=tenant_id, SK=asset_id, on-demand, PITR + deletion protection),
   scoped IAM task role (`s3:{Put,Get}Object` on the bucket, `dynamodb:{PutItem,GetItem}` on the table).
2. Build image (uv, `python:3.12-slim`) → ECR → ECS Fargate service behind an ALB; health `/api/v1/health`.
3. Config via env (`FUP_*`). **Prod:** set `FUP_ADMIN_KEY`; leave endpoint overrides unset (task role).
4. **Local:** `docker compose up -d` (MinIO + dynamodb-local) with `FUP_*_ENDPOINT_URL` set and
   `FUP_BOOTSTRAP_RESOURCES=true`; or run on the host with real AWS creds in the environment.

---

## error-handling-retries

RFC 9457 `application/problem+json` for all domain errors:

| Condition | Status | slug |
|---|---|---|
| Missing `X-Tenant-Id` | 422 | validation-error |
| Empty file / disallowed MIME / bad purpose / bad logical_name | 422 | validation-error |
| File exceeds `max_upload_bytes` | 413 | payload-too-large |
| `asset_id` not found (incl. cross-tenant) | 404 | not-found |
| Missing/invalid `X-Admin-Key` (when gate configured) | 401 | unauthorized |

- S3/DynamoDB transient errors surface as `500` and are retried by the boto3 default retry config.
- Bootstrap is idempotent (head/describe before create) — safe on restart and on provisioned AWS.

**Acceptance gate:** cross-tenant `GET`/download returns `404` (structural isolation); empty upload
returns `422`; disallowed MIME returns `422`; a full upload → metadata → download round-trip returns
the exact bytes.
