# ST3 File-as-a-Service — `file-svc` (spec 08)

## What it is
The single blob-storage path for ST3 — every other service is a consumer; nothing else writes blobs directly. Upload → virus scan → KMS-encrypted, tenant-isolated S3 → pre-signed access, with versioning, retention, and off-ramp export. Full spec: [file-upload/specs.md](../file-upload/specs.md). Architecture: [01-architecture-spec.md](../../foundation/01-architecture-spec.md) §8.5 (encryption), §9 (data). Stack: [02-tech-stack-spec.md](../../foundation/02-tech-stack-spec.md) §4 (S3), §11 (`file-svc` = EKS + S3 + Lambda scan).

## Stack alignment
This spec is **largely consistent** with [02-tech-stack-spec.md](../../foundation/02-tech-stack-spec.md) — minimal supersession:
- Compute: Kubernetes Deployment ✓ (EKS, 02 §7).
- S3 + per-tenant KMS KEK ✓ (02 §4; 01 §8.5). CMK option for enterprise tenants ✓.
- Postgres metadata ✓ (system of record, 01 §9).
- **Virus scan placement:** spec uses a ClamAV sidecar pool; 02 §11 notes "Lambda virus scan." Behaviour is identical; reconcile sidecar-vs-Lambda at provisioning. `RECONCILE-SCAN` (low priority).
- **Notifications:** emit `file.*` events to the Notification Service **over Kafka** (not a direct call) — see [claude.md](../../claude/claude.md) §3 and SEAM-01.

## Tenant / identity (canonical)
Isolation key is **`company_id`** — used as the S3 prefix and the KMS grant key. The spec uses `tenant_id`; map it. `RECONCILE-01`

## Cross-service seams
- Emits `file.uploaded` / `file.infected_quarantined` / `file.deleted` → **Notification Service (10)** — SEAM-01. Those event types must be registered in the notification service.
- Stores the corpus consumed by **DocWeaver (07)** → **RAG (05)** — SEAM-03.

## Acceptance
Spec 08 §14 (AC-FILE-01…07). Isolation — AC-FILE-02 (no cross-tenant read via pre-signed-URL replay / KMS abuse / prefix traversal) and AC-FILE-07 (cross-tenant decrypt fails 100%) — is the gate.
