# 01 — Architecture Spec

**Status:** Draft v1.0
**Owner:** CTO / Platform Architecture
**PRD source:** §2 (System Architecture & Lifecycle), §3 (MAKER), §5 (VIP), §7.4 (Security), §9 (Governance)

---

## 1. Purpose & scope

This document defines the top-level architecture of ST3. It is the umbrella under which the 9 component specs (`02`–`10`) live, and it owns the cross-cutting decisions that those components inherit. It is **not** a per-component design — those are deferred to the dedicated specs.

**In scope.** Two-phase state machine, multi-tenant infrastructure, the Four-View interface contract, the spine (Backbone + MAKER + Decision Intelligence Pipeline), cross-cutting concerns (AuthN/Z, RBAC, audit, observability, cost), regulatory/security posture.

**Non-goals.** Per-component algorithms, UI design, vendor selection rationale below the L2 boundary. Those live in the component specs and the ADRs.

---

## 2. System context (C4 L1)

ST3 is a multi-tenant SaaS operated by Spencer Trask. The supertenant has cross-tenant visibility (no PII). Each portfolio company is an isolated tenant.

```mermaid
flowchart LR
    Founder[Founder / Board]
    Lead[Team Lead]
    Contrib[Contributor]
    ST[Spencer Trask Supertenant]

    subgraph ST3["ST3 Platform"]
        V1[View 1 — Master Strategic Plan]
        V2[View 2 — Milestone Incentive System]
        V3[View 3 — Time-Based Progress Engine]
        V4[View 4 — Cognitive Synchronizer]
    end

    Bedrock[AWS Bedrock — LLM Inference]
    AgentCore[AWS AgentCore — Agent Orchestration]

    Founder -- View 1 / View 2 --> ST3
    Lead -- View 3 --> ST3
    Contrib -- View 4 / focus blocks --> ST3
    ST -- Supertenant ops --> ST3

    ST3 -- LLM inference --> Bedrock
    ST3 -- agent orchestration --> AgentCore
```

---

## 3. Container view (C4 L2)

```mermaid
flowchart TB
    subgraph Frontend["Web (Next.js 16)"]
        V1[View 1 — Master Plan]
        V2[View 2 — Incentive System]
        V3[View 3 — Time-Based Progress]
        V4[View 4 — Cognitive Synchronizer]
    end

    subgraph API["FastAPI Backbone"]
        Router[Routers / 7 Modules]
        Decision[Decision Intelligence Pipeline]
        MAKER[MAKER Engine]
        Orchestrator[Master Orchestrator]
        Ledger[RVI + VP Ledger]
    end

    subgraph Agents["AgentCore Runtime"]
        Council[5+ Council LLMs]
        Twin[Digital Twin Coaches]
        MARC[MARC.AI 39 Agents]
        Modules[Module I–VII Agents]
    end

    subgraph Data["Persistence"]
        Doc[(Document DB<br/>vector search enabled)]
        Redis[(Redis cache)]
        S3[(S3 / File Service)]
    end

    subgraph Cross["Cross-cutting"]
        Notif[Notification Service]
        DocWeaver[DocWeaver]
        RAG[Continuous RAG]
        Auth[Cognito + RBAC]
    end

    Frontend --> Router
    Router --> Decision
    Decision --> MAKER
    MAKER --> Council
    Router --> Orchestrator
    Orchestrator --> Agents
    Router --> Ledger
    Ledger --> Doc
    Router --> Doc
    Router -. via cache .-> Redis
    DocWeaver --> S3
    RAG --> Doc
    MAKER --> Notif
    Notif --> Frontend
```

---

## 4. Two-phase state machine (PRD §2.1)

ST3 is a definitive state machine. **Simulation and Execution do not run in parallel during steady state.**

```mermaid
stateDiagram-v2
    [*] --> Intake : venture deck / plan / website / LinkedIn uploaded
    Intake --> Simulation : seed graph constructed (DocWeaver)
    Simulation --> DecisionGate : Phase 1 complete - 5-Pillar Scorecard ready
    DecisionGate --> Execution : human Red Rectangle = GO
    DecisionGate --> Archived : human Red Rectangle = NO-GO
    Execution --> MonthlyReview : monthly cadence
    MonthlyReview --> Execution : human-approved sandbox diff merged atomically
    Execution --> OffRamp : tenant exit request (G-15)
    OffRamp --> [*]
```

**Key invariant.** The Phase 1 → Phase 2 transition is atomic: the simulated graph freezes; the same graph becomes the production database. There is no copy/migrate step that could introduce drift. The Monthly Operational Review (§2.1.3) runs in a sandboxed clone; only human-approved diffs (Git-style PR pattern from G-05) merge back into the live graph atomically.

---

## 5. Multi-tenant infrastructure (PRD §2.2)

**Schema isolation.** Every milestone and task from X.0 down to X.X.X.X is strictly isolated by `company_id`. Spencer Trask supertenant has cross-tenant aggregate view (no PII); each portfolio company tenant is fully isolated.

**Per-tenant storage:**

- **Document DB (vector search enabled)** — the single system of record per tenant. Holds relational/document state, the RVI ledger, the VP ledger, the audit log, RBAC data, the decomposition graph (Major → Medium → Mini → Nano) and dependency relationships, semantic + reasoning vectors, persistent memory `.md` profiles, coach personas, and 944-library embeddings. Native vector search serves semantic retrieval. Tenant isolation is enforced at the store layer (per-tenant database/collection scoping).

**Write semantics.** Every completed Nano-task writes execution output, confidence score, reasoning trace, and incentive adjustment atomically to the tenant's document store. Partial commits roll back.

**Multi-Agent Consensus.** Nano-task outcomes require K-threshold (default K=4 of 5) consensus from a council of ≥5 LLMs with different architectures and training corpora. Dissenters must produce explicit counter-reasoning to defeat sycophancy. Detail in spec 03.

---

## 6. The Four-View Human Interface

The Backbone is the single source of truth. Humans see only the rolled-up view; the machine operates on millions of Nano-tasks underneath.

| View | Purpose | Primary user | Update cadence | Implementation owner |
|------|---------|--------------|----------------|----------------------|
| View 1 — Master Strategic Plan | High-level Business Plan, Major/Medium milestones, RVI summary | Founder / Board | Event-driven | Frontend + Backend View 1 service |
| View 2 — Milestone Incentive System | Stock/token ledger from shares down to USDC nano-payments; RVI continuously transparent | All team members | Real-time | Frontend + Ledger service |
| View 3 — Time-Based Progress Engine | Monthly/weekly rollups: burn, man-hours, completion, exception flags | Team Leads | Daily / weekly | View 3 service (Leapfrog ownership) |
| View 4 — Cognitive Synchronizer | 4-hour focus blocks, Best Founders coaching, Red Rectangle inbox | Contributors | Continuous | View 4 service + Coaching Layer (Leapfrog ownership) |

**View 4 contract.** No unstructured chat. No open-ended threads. Day is segmented into 4-hour cognitive focus blocks. Each contributor selects a primary Digital Twin from the assigned role-tier roster. The Twin intercepts non-critical notifications, manages agent-to-human escalation boundaries, delivers context-aware knowledge capsules tied to the immediate Nano-task, and provides side-by-side reasoning during Red Rectangles.

---

## 7. The Spine (critical path)

The premortem mandate: spine **first**, end-to-end, in Phase 1, before any module or UI polish.

```mermaid
flowchart LR
    Ingest[Founder Intake] --> Graph[Venture Graph]
    Graph --> MAKER[MAKER Decomposition]
    MAKER --> Vote[K-threshold Vote]
    Vote -->|consensus| Decision[Decision Intelligence Pipeline]
    Vote -->|no consensus| Fallback[Three-tier fallback]
    Decision --> Reversible{Type 1?}
    Reversible -->|yes| Red[Red Rectangle to Human]
    Reversible -->|no| Commit[Atomic Commit]
    Commit --> Ledger[RVI + VP + USDC]
    Ledger --> Views[Four Views]
    Red --> Decision
```

The spine carries every Nano-task. The 7 Modules, Coaching Layer, and MARC.AI all decompose into the spine — they are users of MAKER, not parallel paths.

---

## 8. Cross-cutting concerns

### 8.1 Identity, AuthN, AuthZ

- **OIDC SSO via AWS Cognito**; MFA required for all X.0 and X.X roles; **hardware key** required for supertenant administrators (PRD §7.4).
- **JWT-based session** issued by Cognito post-OIDC; access token lifetime ≤15 minutes; refresh tokens rotated.
- **RBAC** modeled in the document store with role bindings per `(company_id, user_id, role)`; enforced at the FastAPI dependency layer + per-tenant store scoping.
- **Service-to-service** mTLS via SPIFFE/SPIRE inside the cluster; signed JWTs across cluster boundaries.

### 8.2 Audit, traceability, governance

- 100% of decisions, votes, ledger movements logged immutably (PRD §9).
- Structured Decision Report (JSON) emitted via LangSmith for every high-stakes decision; retained 7 years.
- Per-tenant Audit View in the application; supertenant has cross-tenant aggregate view (no PII).
- Quarterly platform-level AAR (After-Action Review) reviews calibration, council Brier scores, decision-quality trends.

### 8.3 Observability

- **Metrics** — OpenTelemetry; Prometheus + Grafana; per-tenant SLO dashboards.
- **Logs** — structured JSON; Loki; per-tenant log streams.
- **Traces** — OpenTelemetry; Tempo for application traces; **LangSmith for decision traces** (regulatory) + **Langfuse for LLM ops traces** (developer).
- **KPIs (platform self-measurement, G-10)** — Nano-tasks/day, agent vs human ratio per tenant, Red Rectangle response time, Brier-score trend, $/VP earned, simulation/reality drift.

### 8.4 Cost control (G-01)

- Per-tenant compute budget with circuit breakers; auto-throttle non-critical decompositions on threshold crossing.
- Per-Nano-task cost tracked as first-class metric.
- Vector storage cost reconciled nightly per tenant.
- Bedrock model cost tracked per agent invocation; routed to cheaper models below complexity threshold.

### 8.5 Encryption & data residency

- TLS 1.3 in transit; AES-256-GCM at rest.
- Per-tenant KEKs in AWS KMS; customer-managed-key (CMK) option for enterprise tenants.
- Data residency selection per tenant (US, EU) at provisioning. HIPAA out of scope for MVP.

### 8.6 Supply-chain security

- SBOM generated on every build (Syft).
- Snyk + Dependabot + secret-scanning in CI.
- Signed container images (cosign); Kyverno enforces signed-image-only at admission.

### 8.7 Incident response

- PagerDuty rotation; 30-minute P1 response SLA; documented IR runbook; tabletop during Phase 3.
- Hard-coded refusal taxonomy for agents (no irreversible action without Red Rectangle ack).
- Adversarial robustness gate (PRD §7.1.3): zero criticals to release.

### 8.8 Security sign-off authorities (PRD §7.5)

Every architectural decision that touches AuthN/Z, tenant isolation, KMS, audit, supply chain, AI safety, or compliance requires **joint countersign** from Ron Buesing and Kevin Latchford. Both signatures are required at Phase Charter (Day 4) and Phase Exit Memo (Day 2 of closing cycle).

---

## 9. Data architecture

```mermaid
flowchart LR
    subgraph SOR["System of Record"]
        Doc[(Document DB<br/>vector search enabled<br/>per tenant)]
    end

    subgraph Cache["Hot Reads"]
        Redis[(Redis 7)]
    end

    subgraph Files["Blob storage"]
        S3[(S3 per-tenant prefix<br/>+ KMS per-tenant)]
    end

    App[FastAPI Backbone] --> Doc
    App --> Cache
    App --> S3
    App -- "semantic / vector queries" --> Doc
    App -- "graph / decomposition queries" --> Doc
```

**Why a single Document DB.** A document store with native vector search is the system of record per tenant. Holding relational/document state, the decomposition graph, semantic vectors, and persistent memory in one engine removes cross-store propagation and the need for a CDC bus. Redis serves hot reads (view rollups, computed RVI values, sessions); S3 holds blobs (decks, plans, deliverables) under a per-tenant prefix and KMS key.

---

## 10. Operational lifecycle

- **Phase 1 (Days 1–30)** — Foundation & Spine. Backbone + MAKER + Decision Pipeline end-to-end on a reference fixture. One verified Nano-task flowing through the atomic write to ledger. Hard gates: backbone integrity + zero critical security findings.
- **Phase 2 (Days 31–60)** — Modules, Coaching, Marketing. 7 Modules light up on the spine. CR Labs StarGrade ported (REQ-MII-0). 25-coach roster online (REQ-COACH-0 + Day-90 minimum). MARC.AI v5 ported (REQ-MARCAI-0). Four-View UI complete. Monthly Operational Review sandbox functional.
- **Phase 3 (Days 61–90)** — Hardening, Pilot & Launch. All §7.3 acceptance criteria green. External pen test, SOC 2 Type I, NYC LL 144 AEDT audit, WCAG 2.1 AA. One real Spencer Trask portfolio company onboarded and operating in Phase 2.

Phase Charter and Phase Exit Memo template enforces gating mechanics (PRD §8.2).