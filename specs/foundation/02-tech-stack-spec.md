# 02 — Tech Stack & Service Component Spec

**Status:** Draft v1.0
**Owner:** Platform Architecture
**PRD source:** referenced throughout; deployment posture per §8

---

## 1. Purpose & scope

This document is the canonical inventory of the technologies that compose ST3. Every component spec (`03`–`10`) references this document for stack baseline. Vendor selection rationale below the L2 boundary lives here so it isn't re-litigated in each component spec.

**In scope.** Languages, frameworks, datastores, AI runtimes, infrastructure, observability, CI/CD, security tooling.

**Non-goals.** Per-component algorithms; UI/UX libraries beyond top-level frame; ML model selection details (those live in the agent orchestration and RAG specs).

---

## 2. Backend stack

| Layer | Choice | Version | Rationale |
|-------|--------|---------|-----------|
| Language | Python | 3.13 | Mature async, type system, AI ecosystem |
| HTTP framework | FastAPI | ≥0.115 | Pydantic-native, async, OpenAPI generation, performance |
| Data validation | Pydantic | ≥2.8 | Type-safe contracts; mirrored to Zod for the frontend |
| ORM | Beanie | 2.0 | Mature; async session; document vector integration |
| Vector ORM bridge | document db vector | 0.3 | When relational + vector is enough (small tenants) |
| Background jobs | arq (Redis) | 0.26 | Async, simple; gracefully degrades; lighter than Celery |
| Package manager | uv | 0.11+ | Fast resolution; workspace support; lockfile reproducibility |
| Build backend | Hatchling | latest | uv-native; clean package config |

**Rejected alternatives.**

- **Django** — heavier than needed; not async-native; ORM less ergonomic for our triple-write pattern.
- **NestJS / Node** — JS-on-backend creates a different language for ML; team is Python-strong.
- **Celery for jobs** — heavyweight broker requirement; arq + Redis covers ≥95% of our queue needs.

---

## 3. Frontend stack

| Layer | Choice | Version | Rationale |
|-------|--------|---------|-----------|
| Framework | Next.js | 16.x | App Router maturity; RSC + server actions; production-grade SSR/ISR |
| UI runtime | React | 19.x | Concurrent features; transition API for view updates |
| Language | TypeScript | 5.9+ | Type safety end-to-end |
| Styling | Tailwind CSS | 4.x | Utility-first; design-tokens aligned with brand layer |
| Component primitives | shadcn/ui + Radix | latest | Accessible primitives; copy-into-repo (not dependency lock) |
| Forms | react-hook-form + Zod | latest | Type-safe forms; Zod for runtime validation matching Pydantic |
| Data fetching | TanStack Query | 5.x | Cache, retry, optimistic updates; pairs with server actions |
| Notifications (in-app) | sonner | 2.x | Toast UX; lightweight |
| Icons | lucide-react | 1.14+ | Tree-shakable; consistent visual language |
| Charts | Recharts | latest | View 1/2/3 rollups; declarative; SSR-friendly |
| Tests | Vitest + Testing Library | latest | Fast, ESM-native |
| Package manager | pnpm | 11.x | Workspace support; disk-efficient |

**Frame ownership per View.**

- **View 1 / View 2** — server components heavy, real-time RVI updates via WebSocket subscription.
- **View 3** — calendar/timeline-heavy; React Big Calendar wrapped for our domain.
- **View 4** — keyboard-first, focus-block-aware, distraction-minimized; custom layout.

---

## 4. Data stores

| Store | Version | Role | Tenant model |
|-------|---------|------|--------------|
| **Document DB** |  | System of record; RVI/VP ledger; audit log; embeddings for small tenants | Schema-per-tenant + RLS |
| **Redis** | 7.x | Hot cache (view rollups, RVI computed values, session); arq queue backend | Key-prefix per tenant |
| **S3** | latest | File storage (decks, plans, deliverables) | Prefix + KMS key per tenant |

**Backup posture.**


---

## 5. AI runtime

| Component | Choice | Notes |
|-----------|--------|-------|
| LLM gateway | **Amazon Bedrock** | Primary inference path; multi-vendor (Anthropic, Mistral, Cohere, Meta); per-tenant cost tracking |
| Agent runtime | **AgentCore Runtime** (Amazon Bedrock AgentCore) | Hosts every agent (Council members, Digital Twins, Module agents, MARC.AI agents); isolated execution; managed scaling |
| Agent framework | **Strands** (Python) | Bedrock-aligned agent framework; tool-use; multi-step reasoning |
| Embeddings | **Bedrock Titan** + **Cohere Embed** (council redundancy) | Per-tenant model pinning; version pinned in metadata |

**Council diversity policy** (G-07, G-13). The default 5-LLM council MUST draw from ≥3 different vendors. Architectural diversity is enforced at council provisioning time; misconfiguration fails CI.

**Model pinning.** Every agent identifies as `(model, model_version, system_prompt_hash, training_data_fingerprint)`. Pinned per tenant. Version upgrades pass the Brier calibration regression suite before promotion.

---

## 6. Messaging & CDC

| Component | Choice | Role |
|-----------|--------|------|

---

## 7. Infrastructure

| Layer | Choice | Notes |
|-------|--------|-------|
| Cloud | **AWS** | us-east-1 (primary), |
| Container registry | **ECR** with cosign signing | Signed images only; Kyverno enforces |
| Secrets | **AWS Secrets Manager** | Per-tenant secrets; rotation; KMS-backed |
| Configuration | **AWS Parameter Store** | Non-secret config; hierarchical |

**Local dev stack.** Docker Compose with documentDB, Redis, FastAPI (uv + uvicorn + bind-mount), Next.js (pnpm dev + bind-mount). Per the X-Combinator scaffold work; see `/docker-compose.yml` and `/Makefile`.


---

## 8. Observability & telemetry

| Tool | Role |
|------|------|

**KPI dashboards (G-10).**

---

## 9. Security tooling


---

## 10. CI/CD


---
