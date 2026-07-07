# file-upload-service (ST3)

FastAPI file service — you upload a file, the service stores it and hands it back on request.
Storage (S3 for bytes, DynamoDB for metadata) is an internal detail; the API never exposes it.

## API
| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/v1/health` | liveness |
| POST | `/api/v1/files/upload` | upload a file (multipart) → `201` asset metadata |
| GET | `/api/v1/files/{asset_id}` | read metadata |
| GET | `/api/v1/files/{asset_id}/download` | download the bytes |

Every `/api/v1/files/*` request needs `X-Tenant-Id`. If `FUP_ADMIN_KEY` is set, also `X-Admin-Key`.

**Fields:** `purpose` = logical bucket (e.g. `reports`); `logical_name` = the file's display name
shown/renamable in the UI (defaults to the uploaded filename); `asset_id` = internal id (ULID).

## Upload / download (curl)
```bash
echo "hello" > note.txt                       # must be non-empty (empty file -> 422)
BASE=http://localhost:8080
ID=$(curl -s -X POST $BASE/api/v1/files/upload -H "X-Tenant-Id: acme-corp" \
      -F file=@note.txt -F purpose=reports | python3 -c 'import sys,json;print(json.load(sys.stdin)["asset_id"])')
curl -s $BASE/api/v1/files/$ID          -H "X-Tenant-Id: acme-corp"          # metadata
curl -s $BASE/api/v1/files/$ID/download -H "X-Tenant-Id: acme-corp"          # bytes
```
Swagger: http://localhost:8080/docs

## Run
- **Real AWS:** set creds in the env (`AWS_ACCESS_KEY_ID/SECRET/SESSION_TOKEN`) plus
  `FUP_S3_BUCKET`, `FUP_DYNAMO_TABLE`, `FUP_BOOTSTRAP_RESOURCES=true`, then
  `uv run uvicorn file_upload.main:app --port 8080`.
- **Local (offline):** `docker compose up -d` from `services/` (MinIO + dynamodb-local); the
  `FUP_*_ENDPOINT_URL` vars point the service at them.

## Design
- **Metadata:** DynamoDB `file-assets`, `PK=tenant_id`, `SK=asset_id` → tenant isolation is
  structural (wrong tenant = key miss = 404, never a cross-tenant read).
- **Blobs:** S3 key `{tenant_id}/{purpose}/{asset_id}/{logical_name}`.
- **Errors:** RFC 9457 `application/problem+json`. **Trace:** `X-Trace-Id` per request.
- Deferred (vs ST3 spec 08): virus scan, per-tenant KMS, versioning, legal hold, off-ramp.
