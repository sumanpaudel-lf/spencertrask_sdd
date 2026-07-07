# ST3 — Software Design Documents (SDD Package)

**Product:** ST3 — Spencer Trask Hybrid Human-AI Venture Operating System
**Source PRD:** ST3 PRD v7.0 (Kimberlin / Edwards, Spencer Trask & Company; CR Labs / LeapFrog development partner)
**SDD package owner:** Leapfrog Engineering
**Status:** Draft v1.0 — for senior architecture review
**Last revised:** 2026-05-11

---

## Reading order

### Component specs (cross-cutting infrastructure)

```
00-product-spec.md                 Product vision, users, success criteria, scope, constraints
01-architecture-spec.md            System architecture, C4 L1/L2, lifecycle state machine, cross-cutting
02-tech-stack-spec.md              Languages, frameworks, data stores, AI runtimes, infra, observability
03-maker-service-spec.md           MAKER Execution Engine: decomposition + K-threshold voting + Red Rectangle
04-agent-orchestration-spec.md     Strands + AgentCore: agent identity, lifecycle, Master Orchestrator, council policy
05-continuous-rag-spec.md          Continuous RAG over operational content (memory profiles, 944 library, coach corpora)
06-knowledge-base-indexing-spec.md Triple-write (Postgres + Neo4j + Pinecone), CDC, embedding lifecycle
07-docweaver-spec.md               Document Intelligence Layer for venture intake (deck / plan / website / LinkedIn)
08-file-as-a-service-spec.md       Centralized file API: upload, scan, store, retrieve, retention
09-caching-layer-spec.md           Redis caching for view rollups, RVI, session, hot paths
10-notification-service-spec.md    Red Rectangle channels, push, voice, email, in-app, audit
11-coding-standards-spec.md        Python (FastAPI, Pydantic, SQLAlchemy) + TypeScript (Next.js 16, React 19) standards; API conventions; testing; security coding; CI gates; anti-patterns
```

### Feature specs (user-facing capabilities + ST3-specific surfaces)

```
12-four-view-interface-spec.md         View 1 (Master Plan) + View 2 (Incentive Ledger UI); WebSocket fan-out; brand layer
13-view-3-spec.md                      Time-Based Progress Engine (Suman Paudel / Leapfrog); weekly + monthly rollups; MBE alerts; cognitive-load G-14; MOR agenda
14-view-4-spec.md                      Cognitive Synchronizer (Suman Paudel / Leapfrog); 4-hour focus blocks; inline Twin coaching; Red Rectangle Companion; break enforcement; persona disclosure G-21
15-decision-intelligence-pipeline-spec.md  Cynefin / Reversibility / Debate Engine (17 personas) / Assumption + Bayesian / Brier / AAR / Karpathy Loop / LangSmith
16-coaching-layer-spec.md              Digital Twins; REQ-COACH-0 CR Labs port; 25-coach Day-90 roster; calibration suite ≥20 historical decisions; G-21/22/23/24
17-module-2-stargrade-spec.md          REQ-MII-0 CR Labs port; Team Formation + Single Hire modes; 11 sub-milestones (Steps A-K); 6 Operator gates; EEOC + NYC LL 144 AEDT; G-16 through G-20
18-marc-ai-spec.md                     REQ-MARCAI-0 Jamie Dunne v5 port-not-rewrite; 8 departments × 39 agents; brand layer; push-to-publish gating; G-25 through G-28
19-venture-incentive-program-spec.md   VP / RVI / USDC ledger; Circle Programmable Wallets; jurisdictional quarantine; daily reconciliation zero-drift; G-12 + G-20
```

### Deferred to v1.1 (not in this package)

- **Lifecycle Modules spec** — Module I (Product Selection), Module III (Product Dev), Module IV (Business Plan), Module V (Capital), Module VII (Continuing Growth). PRD content for these is thinner and sourced from the E-Manual; cross-module data contracts owned by spec 17 (G-17).
- **Monthly Operational Review spec** — Sandbox fork + Rogues' Gallery + git-style PR merge with rollback (G-05). MOR agenda pull surface is owned by spec 13; full sandbox internals deferred.
- **ADR pack** — ADR-001 through ADR-018 + per-component ADRs are referenced across all 20 specs but not drafted as individual records. Draftable from spec content directly; surfaced in `docs/adr/` per spec 11 §9.3.

---

## SDD template (used uniformly across all component specs)

Every component spec in this package follows the same 14-section skeleton. The senior reviewer can navigate any of the 9 component specs and find requirements in §3, interfaces in §6, failure modes in §8, etc.

```
1.  Purpose & scope                 What this is for; explicit non-goals
2.  Context within ST3              Where it sits; upstream/downstream
3.  Functional requirements         FR-N, each traceable to PRD §
4.  Non-functional requirements     NFR-N: latency, scale, cost, availability
5.  Architecture                    Internal design, modules, data flow
6.  Interfaces                      Inbound API + outbound dependencies
7.  Data model & persistence        Entities, stores, retention, tenant isolation
8.  Failure modes & resilience      Degraded modes, retries, idempotency
9.  Security & compliance           AuthN/Z, audit, regulatory mapping
10. Observability                   Metrics, logs, traces, SLOs
11. Operations                      Deploy, scale, runbook headlines
12. Open questions & risks          Mapped to PRD gap register (G-NN)
13. ADRs referenced                 Architecture decision records
14. Acceptance criteria             Traceable to PRD §7.3 where applicable
```

---

## Hard-gate criteria (from PRD §8.1) traced through this package

The PRD names two hard-gate categories for phase exits. Every spec in this package addresses them explicitly:

| Hard gate | Specs that own it |
|---|---|
| Backbone integrity — Nano-task propagation, triple-write atomicity, MAKER K-threshold consensus, RVI/ledger reconciliation | 01-architecture, 03-maker, 06-kb-indexing, **19-vip** |
| Zero critical security findings | 01-architecture (cross-cutting), every component §9, every feature §10 |

Phase-2 gating PRD requirements traced through the feature specs:

| Requirement | Spec | Gating |
|---|---|---|
| REQ-MII-0 — CR Labs StarGrade port baseline | **17-module-2-stargrade** | Week-5 gap-fit assessment signed; Week-6 E2E Gate 0 → Time Base record |
| REQ-COACH-0 — CR Labs ingestion pipeline + 5-coach baseline | **16-coaching-layer** | Week-7 deployment-validation report before net-new coach production |
| REQ-MARCAI-0 — Jamie Dunne v5 prototype port (not rewrite) | **18-marc-ai** | Week-7 port-validation report (agent parity, orchestration parity, brand-layer round-trip, ≥20 reference scenarios) |
| 5-Pillar Innovation Scorecard | 03-maker, **15-decision-intelligence-pipeline** | Guardrail before commit; sub-threshold halts + Red Rectangle |
| USDC settlement <60s P95 + zero ledger drift | **19-venture-incentive-program** | PRD §7.2 + §7.3 AC-5 |
| Cognitive-load monitoring (G-14) | **13-view-3**, **14-view-4** | Privacy-preserving aggregation; HR + Compliance sign-off |

Advisory gates (ADRs, vendor contracts, premortem, DoD, accessibility, KT, NYC LL 144, SOC 2) are tracked per the PRD §8.1 posture but do not unilaterally block phase exit.

---

## Conventions used in every spec

- **PRD references**: cite as `(PRD §3.2)`, `(PRD G-07)` for the gap register.
- **Requirements**: `FR-MAKER-01`, `NFR-MAKER-01` — component-prefixed and sequential.
- **Diagrams**: Mermaid embedded in markdown; renders on GitHub/GitLab/most IDEs.
- **Decisions**: "Decision:" lines call out a chosen path; "Alternative:" lines record what was considered and why rejected.
- **Open questions**: tagged `[OPEN]` and tracked at end of each spec.
- **Security sign-off authorities**: where a decision touches a §7.5 surface, the spec calls out Ron Buesing / Kevin Latchford countersign as a gating condition.

---

## Glossary

The PRD §10.1 glossary is canonical. Key terms used throughout this package:

- **Backbone** — the unified Four-View interface + business planning + incentive system; single source of truth.
- **MAKER** — Maximal Agentic decomposition + K-threshold voting + Red Rectangle escalation.
- **Red Rectangle** — mandatory human-judgment interrupt: red-bordered UI + push + voice with full reasoning trace.
- **Triple-Write** — atomic write to PostgreSQL (relational) + Neo4j (graph) + Pinecone (vector).
- **RVI** — Relative Value Index; per-task score driving VP, USDC, stock-token settlement.
- **VP** — Venture Points; internal incentive currency convertible to USDC and stock tokens.
- **K-threshold** — minimum agreement among council voters (default 4 of 5).
- **Cynefin Classifier** — decision-domain classifier (Simple, Complicated, Complex, Chaotic).
- **Type 1 / Type 2** — irreversibility classification; Type 1 always Red Rectangle.
- **Supertenant** — Spencer Trask itself, with platform-wide cross-tenant visibility.
