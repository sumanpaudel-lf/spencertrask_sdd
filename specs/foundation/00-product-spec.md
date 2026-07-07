# 00 — Product Spec

**Status:** Draft v1.0
**Owner:** Product (CPO) + Spencer Trask (Kimberlin, Edwards)
**PRD source:** §1, §2, §5, §7.3, §8

---

## 1. Mission

Spencer Trask is building **ST3**, a hybrid human–AI integrated innovation engine that combines agentic workflows, proprietary multi-modal databases, and a self-learning time- and incentive-centered planning backbone to eliminate the primary failure modes of new ventures and systematically generate unprecedented success rates and investor returns (PRD §1.1).

ST3 simulates venture development before capital is committed (Design-for-Manufacturing borrowed from semiconductor manufacturing), then transitions to an execution OS where specialized AI agents perform 70–80% of tactical work while humans retain authority over irreversible decisions, strategic pivots, and judgment-laden actions.

The system delivers peer-reviewed, dynamic scoring of the innovation process guided by Just-in-Time coaching via Digital Twins of the Best Founders of all time.

---

## 2. Strategic thesis & premortem

**Thesis** (PRD §1.2). Symbiotic execution: AI handles tactical volume; humans handle judgment. Peer-reviewed research indicates a 98% success rate for teams that achieve top performance on the proprietary 5-Pillar Innovation Scorecard (944-team Blockbuster Reference Library). Extreme incentive transparency via the Four-View Backbone drives team performance; Management-by-Exception and Superforecaster techniques ensure errors are immediately detected and corrected.

**Premortem** (the key v1 lesson). The greatest risk to ST3 is building polished agent UIs and voice demos while the **Backbone, MAKER engine, and Decision Intelligence Pipeline remain half-finished** — broken bidirectional propagation in the graph, RVI-to-stock reconciliation never reaching real-time consistency, and the 7 Modules becoming siloed prototypes.

**Mitigation** (drives the architecture). Backbone + MAKER + Decision Intelligence Pipeline are the critical path. Built first, end-to-end, in Phase 1. Module completion and UI come after the spine is verifiably propagating value.

---

## 3. Target users & personas

ST3 serves two user groups within a multi-tenant platform.

**Spencer Trask supertenant** — the firm itself, with platform-wide cross-tenant visibility (no PII), responsible for portfolio operations and venture creation.

**Portfolio company tenants** — each onboarded venture, schema-isolated by `company_id`, with role-bounded access to its own Venture Graph.

Personas (RBAC tier in parens, mapped to PRD §2.2):

- **Founder / Board** (X.0 owner) — strategic outcomes; sees View 1 + View 2; primary recipient of Red Rectangles on Type 1 decisions.
- **Team Lead** (X.X owner) — tactical deliverables; lives in View 3 (Time-Based Progress Engine); accountable for Medium milestones.
- **Contributor** (X.X.X executor) — work packages; lives in View 4 (Cognitive Synchronizer); paired with assigned Digital Twin coach.
- **Executive** (function-specific, e.g. CRO, CFO, CTO) — function-tier coaches; cross-View visibility; consults Rogues' Gallery during Monthly Operational Review.
- **Agent swarm** (X.X.X.X executor) — autonomous on Nano-tasks; visible only via View 4 daily focus blocks; subject to K-threshold consensus before commit.
- **Compliance Lead** — owns SOC 2, GDPR, NYC LL 144 (AEDT) operations; signs off Phase Charters and Phase Exit Memos.
- **Security Sign-Off Authorities** (PRD §7.5) — Ron Buesing, Kevin Latchford; independent of build org; joint signature required on security-bearing phase exits.

---

## 4. Jobs-to-be-done

1. **Onboard a new venture** (G-09). Founder uploads deck + plan + website + LinkedIn → 60-minute structured intake produces seed Venture Graph → Phase 1 Simulation runs end-to-end → human Decision Matrix gates GO/NO-GO.
2. **Execute against the plan**. On GO, the simulated graph transitions atomically into the live execution database. Agents execute 70–80% of Nano-tasks; humans receive Red Rectangles on Type 1 surfaces, deadline drift, scorecard pillar drops, and compliance triggers.
3. **Earn and settle incentives in real time**. Verified Nano-task → RVI computation → VP credited → USDC nanopayment (Circle) → stock-token ledger updated, all within <2s P95 propagation across the Four-View Backbone.
4. **Stress-test the plan monthly**. Sandbox forks the live graph; the Rogues' Gallery + Best Founders council perform adversarial critique; only human-approved diffs merge back atomically.
5. **Get coaching in the moment**. Each contributor selects a primary Digital Twin from the 25-coach roster (PRD §2.4.2). The Twin delivers task-context guidance during View 4 focus blocks, intercepts non-critical notifications, and provides a side-by-side analysis when a Red Rectangle is raised.
6. **Produce marketing & investor communications at venture-OS quality**. MARC.AI's 39 specialist agents (PRD §4.6.6) run as the canonical communications engine; press wire, investor letters, and named-principal statements gate through Red Rectangle.
7. **Hire with documented, auditable prediction**. StarGrade (Module II / PRD §4.2) converts hiring from a search problem into a scored prediction with 12-month MBO accountability and EEOC + NYC LL 144 compliance built in.
8. **Exit cleanly**. Portable tenant export (Postgres + Neo4j + Pinecone + memory `.md` + ledger CSV) cryptographically signed and delivered within 30 days of off-ramp request (G-15).

---

## 5. Success criteria

From PRD §1.3 and §7.3:

| ID    | Criterion |
|-------|-----------|
| SC-1  | One ingested venture concept produces a complete decomposed Venture Graph (Major → Medium → Mini → Nano) with verified MAKER consensus and Red Rectangle escalation end-to-end. |
| SC-2  | Hybrid behavior: agents autonomously close ≥70% of Nano tasks in a controlled pilot; humans handle 100% of Type 1 + judgment-flagged tasks via Red Rectangles. |
| SC-3  | RVI updates propagate to stock/token ledger with <2s P95 reconciliation lag across all four views. |
| SC-4  | Zero P1 defects open at launch; ≥95% code coverage on the Backbone; security audit passed with no critical findings. |
| SC-5  | ≥25 calibrated Digital Twin coaches accessible across CEO (5), Product (4), Sales (4), CFO (4), CTO (4), CMO (4); CR Labs 5-coach baseline counts toward minimum. |
| SC-6  | One Spencer Trask portfolio company fully onboarded and operating in Phase 2 (Execution Mode) by Day 90. |
| SC-7  | External pen test passed; SOC 2 Type I readiness scorecard complete; SOC 2 Type II audit kicked off by Day 90. |
| SC-8  | View 1–4 web interfaces pass WCAG 2.1 AA. |

Hard-gated for phase exit (PRD §8.1): SC-1, SC-3, SC-4 (Backbone + security). Advisory at phase exit: SC-2, SC-5, SC-6, SC-7, SC-8.

---

## 6. In scope / out of scope

**In scope.**

- Backbone (Four-View Human Interface + Venture Graph + RVI/VP ledger + USDC settlement).
- MAKER engine (decomposition, K-threshold voting, Red Rectangle escalation).
- Decision Intelligence Pipeline (Cynefin, Reversibility Gate, Debate Engine, Brier scorer, AAR, LangSmith tracing).
- All 7 Modules (Module I–VII), with Module II inheriting from the CR Labs StarGrade baseline (REQ-MII-0).
- Coaching Layer with ≥25 calibrated Digital Twins (REQ-COACH-0, REQ-COACH roster minimum).
- MARC.AI Marketing OS ported from Jamie Dunne's v5 HTML prototype (REQ-MARCAI-0).
- Multi-tenant infrastructure with triple-write persistence + RBAC + audit (PRD §2.2, §9).
- SOC 2 Type I readiness + NYC LL 144 AEDT compliance + EEOC adverse-action workflow.
- Tenant off-ramp / data export (G-15).
- One real Spencer Trask portfolio company onboarded as Phase 3 pilot.

---

## 7. Constraints

| Category | Constraint | Source |
|----------|-----------|--------|
| Architecture | Spine-first critical path: Backbone + MAKER + Decision Pipeline before Modules / UI | PRD §1.2 premortem |
| Inherited code | Module II must port from CR Labs StarGrade v1.4 baseline (~50% complete); MARC.AI v5 must port from Jamie Dunne's HTML prototype; coach pipeline must port from CR Labs ingestion module + 5 coaches | REQ-MII-0, REQ-MARCAI-0, REQ-COACH-0 |
| Regulatory | EEOC + NYC LL 144 AEDT before any NYC tenant; SOC 2 Type I by Day 90; GDPR/CCPA DSAR workflows operational at launch | PRD §7.4, G-08, G-18 |
| Cost | Per-tenant compute budgets with circuit breakers; $/Nano-task and $/VP tracked as first-class KPIs | G-01 |
| Sourcing | People Data Labs primary; fallback sourcing provider certified by Day 90 | G-19 |
| IP | Coach personas require counsel-cleared sourcing (authorized biographies, archived interviews, public speeches); no scraped material; explicit "AI persona inspired by..." disclosure on every coach response | G-21, G-23 |
| Security sign-off | Ron Buesing + Kevin Latchford joint signature required on every security-bearing phase exit | PRD §7.5 |

---

## 8. Stakeholders & sign-off authority

- **Document owners (PRD):** Kevin Kimberlin, Neil Edwards (Spencer Trask).
- **Development partner:** LeapFrog (CR Labs).
- **Phase Charter signers (PRD §8.2):** CPO + CTO + Compliance Lead + Ron Buesing + Kevin Latchford + pilot founder.
- **Phase Exit Memo signers (PRD §8.7.7):** identical to Charter signers.
- **MARC.AI source author:** Jamie Dunne (CCO, Spencer Trask).
- **Coaching Council:** approves coach persona selections at the start of Phase 2 (PRD §2.4.2).
- **Steering Committee (weekly):** CPO + CTO + Compliance Lead + Kevin Kimberlin.
- **Board update cadence:** bi-weekly; one Red Rectangle event if a hard gate is at risk.

---


---

## 10. Acceptance criteria (Product layer)

Drawn from PRD §7.3 (cross-referenced in each component spec where relevant):

| ID    | Acceptance |
|-------|------------|
| AC-1  | Backbone end-to-end ingestion → execution → ledger update on a reference venture, zero data loss across 1,000 consecutive runs. |
| AC-2  | MAKER K-threshold voting reaches consensus on ≥99% of decompositions; remaining ≤1% correctly escalated to Red Rectangle. |
| AC-3  | 100% of high-stakes decisions produce a Structured Decision Report (JSON) in LangSmith with full Cynefin classification, debate transcript, AAR. |
| AC-4  | Penetration tester cannot read or modify tenant B's data while authenticated as tenant A across 100 attempted exploits. |
| AC-5  | Daily reconciliation between Nano-task ledger, VP ledger, USDC on-chain settlement shows zero drift over 30 consecutive days. |
| AC-6  | One real Spencer Trask portfolio company completes Phase 1 Simulation Mode and transitions to Phase 2 Execution Mode by Day 85. |
| AC-7  | External pen test + SOC 2 readiness assessment complete with zero critical findings at launch. |
| AC-8  | View 1–4 pass WCAG 2.1 AA; Twin voice coaching available in English with i18n on roadmap. |
