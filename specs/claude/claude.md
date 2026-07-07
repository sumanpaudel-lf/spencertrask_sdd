# ST3 — Spec-Driven Development Guide

> Always loaded by Claude Code. Kept deliberately lean — the detail lives in `specs/` and in each skill, loaded on demand. This file is the canon every task needs regardless of which service it touches.

## 0. What this repo is

ST3 is built **spec-first**. `specs/` is the single source of truth. Generate code only from the specs; do not invent requirements. When a fact isn't in a spec, say so rather than guessing.

## 1. Spec precedence (read first)

Foundation specs are authoritative and **override component specs where they conflict on stack or cross-cutting concerns**:

1. `specs/foundation/00-product-spec.md` — scope, personas, success criteria, in/out of scope.
2. `specs/foundation/01-architecture-spec.md` — cross-cutting architecture (state machine, multi-tenancy, spine, security), ADR index.
3. `specs/foundation/02-tech-stack-spec.md` — **canonical stack.** Per its §1, no component spec re-litigates stack.

Component specs (`03`–`10`) are authoritative on **their own component's behavior, API contract, and data model**, and **subordinate on stack**.

Conflict rule: foundation wins on stack + cross-cutting; component wins on its own domain logic. If it's still ambiguous, or two specs disagree on something neither clearly owns → **STOP, leave `// TODO(RECONCILE-NN)`, surface it.** Do not pick.

## 2. Canonical stack (from `specs/02` — never substitute)

- **Backend:** Python 3.13 + FastAPI + Pydantic v2 + SQLAlchemy (async). **Not** Node/NestJS.
- **Frontend:** Next.js 16 / React 19 / TypeScript / Tailwind 4 / shadcn-Radix.
- **Datastores:** Document DB (Serverless) (system of record), Redis 7 (cache + arq jobs), S3 (blobs).
- **Bus / CDC:** SQS for inter-service eventing.
- **Compute:** ECS Fargate.
- **Agents:** Amazon Bedrock + AgentCore Runtime + Strands.
- **Notifications transport:** SES, SQS, Event Bridge
- **Tracing:** Cloud Watch, Cloud Trails, Agent Core Observability

## 3. Cross-cutting reconciliations (apply everywhere)

- **[RECONCILE-01] Tenant key = `company_id`** on the wire and in schema (PRD / 00 / 01 §5). Map any `tenant_id` / `tenantId` in older specs → `company_id`.
- **[RECONCILE-02] Correlation id:** one id propagated end-to-end via OpenTelemetry. Header `X-Correlation-ID` ↔ log field `correlation_id`.

## 4. SDD conventions
- TBD

## 5. Skill router

| Working on | Skill | Spec |
|---|---|---|
| MAKER decomposition / K-vote / Red Rectangle escalation | `st3-maker` | 03 *(not yet written)* |
| Agent orchestration / AgentCore | `st3-orchestrator` | 04 *(TBD)* |
| RAG / Blockbuster / 944 retrieval | `st3-rag` | 05 |
| KB indexing / CDC consumers | `st3-indexer` | 06 *(TBD)* |
| Document parsing / extraction | `st3-docweaver` | 07 *(TBD)* |
| File storage / upload / virus scan | `st3-file-service` | 08 |
| Caching layer | `st3-cache` | 09 *(TBD)* |
| Notifications / alerts / Red Rectangle delivery | `st3-notifications` | 10 |

Foundation context (00/01/02): read the file in `specs/foundation` directly when you need depth; don't load all three by default.