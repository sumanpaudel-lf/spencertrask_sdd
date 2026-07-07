# LLM Council Service — `council-svc`

> **Component-architecture spec.** Follows the uniform service template (`specs/template/component-architecture-template.md`).
> **New spec** (no prior document). Derived from architecture + PRD; the **MAKER engine** (spec 03, not yet written) is the primary caller and owns decomposition — this service owns **voting/consensus** only. Seam marked `SEAM-MAKER`.
> **Owner:** Suman / Leapfrog.
> **Reads:** `specs/foundation/01-architecture-spec.md` §5 (Multi-Agent Consensus, K-threshold), §7 (spine), §8.2 (audit / LangSmith), `02-tech-stack-spec.md` §5 (Bedrock + AgentCore + Strands, council diversity policy), `specs/claude/claude.md` §2–3.
> **PRD source:** §2.2 (K-threshold consensus), §3 (MAKER), §7.1.3 (adversarial robustness), §9 (audit). Gaps: G-07, G-13 (council diversity).
>
> **Markers:** `[RECONCILE-NN]` = real conflict, human decision. `[OPEN-NN]` = undecided design point.

---

## name

`llm-council` (a.k.a. `council`, `council-svc`).

---

## overview

The LLM Council is ST3's **multi-agent consensus engine**. Given a proposal (a decomposition, a decision, or a Nano-task outcome to ratify), it fans the proposal out to a council of **≥5 LLMs drawn from ≥3 different vendors/architectures**, collects independent votes with reasoning, and computes **K-threshold consensus** (default K = 4 of 5). Dissenters must produce explicit **counter-reasoning** to defeat sycophancy. On consensus it returns a ratified result with a full reasoning trace; on no-consensus it runs a bounded fallback ladder and, failing that, escalates a **Red Rectangle** to a human. Every vote and decision is written immutably as a Structured Decision Report (LangSmith + audit store), 7-year retention.

It is **not** the MAKER decomposer (spec 03) and **not** the Decision Intelligence Pipeline (Cynefin/Debate Engine, spec 15) — it is the voting primitive both of them call.

---

## implemented (v0.2 — real Bedrock, demo build)

The running implementation in `services/council-svc/` (host + real AWS) is:
- **Council members (real Bedrock, called in parallel via Converse):** **Amazon Nova Pro** (`us.amazon.nova-pro-v1:0`), **Claude Haiku 4.5** (`us.anthropic.claude-haiku-4-5-20251001-v1:0`), **Claude Sonnet 4.6** (`us.anthropic.claude-sonnet-4-6`, low reasoning effort). ≥3 members / ≥2 vendors (diversity enforced, fail-closed).
- **Main judge:** **Claude Opus 4.6** (`us.anthropic.claude-opus-4-6-v1`) — receives the proposal + all member ballots and synthesizes the final verdict (weighs dissent, doesn't just count votes).
- Each member returns a structured ballot `{vote, confidence, reasoning}`; dissenters must give a concrete objection (anti-sycophancy).
- **Flow:** parallel member ballots → K-threshold tally → Opus judge verdict → outcome. **Type-1 (irreversible) always escalates** regardless of the judge (mandatory Red Rectangle; judge verdict is advisory). Idempotent on `(company_id, proposal_id)`; every decision persisted to **DynamoDB** (`council-decisions`, `PK=company_id`, `SK=proposal_id`) as a Structured Decision Report.
- **Endpoints:** `POST /v1/council/vote` → `{ outcome, consensus{k,n,agree}, ballots:[{display, vendor, model, vote, confidence, reasoning, effort}], dissent, judge{display, model, outcome, rationale}, decision_report_id }`; `GET /v1/council/decisions/{id}`; `GET /v1/council/roster`.
- Verified e2e: a well-hedged proposal drew Nova=approve / Haiku=reject / Sonnet=reject → Opus judge **REJECTED** citing the unrebutted TAM/validation concerns; Type-1 proposal escalated; idempotency + header-guard confirmed.

Deferred/prod: AgentCore/Strands hosting (demo calls Bedrock Converse directly); SQS `council.*` events → Notification Service; bounded fallback ladder (the Opus judge subsumes it here); Brier calibration.

---

## functional-requirement

*What this service must do technically. **No side effects to another component's architecture:** council-svc reads grounding context via the RAG retrieval API (read-only), invokes models via Bedrock/AgentCore, writes only its own ballots + decision-report store, and emits events — it never mutates the venture graph, the ledger, or another service's data. Committing the ratified result is the **caller's** responsibility.*

| ID | Requirement | Source |
|----|-------------|--------|
| FR-COUNCIL-01 | Accept a vote request for a proposal and return a ratified decision or an escalation | 01 §5 |
| FR-COUNCIL-02 | Fan out to a council of ≥5 members in parallel; each votes independently | 01 §5 |
| FR-COUNCIL-03 | Enforce **diversity**: council draws from ≥3 vendors; misconfiguration fails CI / rejects at provisioning | G-07, G-13, 02 §5 |
| FR-COUNCIL-04 | Compute **K-threshold** consensus (default K=4/5; configurable per decision class) | PRD §2.2 |
| FR-COUNCIL-05 | Require dissenters to emit explicit counter-reasoning; record it (anti-sycophancy) | 01 §5 |
| FR-COUNCIL-06 | **Model pinning**: each member identified by `(model, model_version, system_prompt_hash, training_data_fingerprint)`, pinned per tenant | 02 §5 |
| FR-COUNCIL-07 | On no-consensus, run a bounded fallback ladder, then escalate a **Red Rectangle** to a human | 01 §7 |
| FR-COUNCIL-08 | Emit a Structured Decision Report (JSON) per vote to LangSmith + audit store; 7-yr retention | 01 §8.2, §9 |
| FR-COUNCIL-09 | Optionally fetch grounding context from rag-svc before voting (read-only) | SEAM-RAG |
| FR-COUNCIL-10 | Idempotent on `(company_id, proposal_id)`: re-submitting a decided proposal returns the recorded decision, not a re-vote | new |

---

## non-functional-requirement

### scaling
- **NFR-COUNCIL-01** Council round (5 members, parallel) returns within **< 8 s P95** for standard proposals `[OPEN-LAT]` (bounded by slowest member + aggregation; long-running classes go async).
- Members run on AgentCore Runtime with managed scaling; the orchestrator is stateless on ECS Fargate. Per-tenant concurrency caps prevent one tenant exhausting Bedrock quota.
- **Cost control (G-01):** per-Nano-task council cost tracked; below a complexity threshold, route to cheaper models; circuit-breaker on per-tenant budget overrun.

### security
- Tenant-pinned model rosters; council membership and prompts are tenant-scoped config. Adversarial-robustness gate (PRD §7.1.3): zero critical findings to release. Hard-coded refusal taxonomy — **no irreversible (Type 1) action ratified without a human Red Rectangle ack**.

### reliability
- **NFR-COUNCIL-02** Consensus reached on **≥99%** of decompositions; remaining ≤1% correctly escalated (PRD AC-2).
- Degrades safe: if a member is unavailable, the round proceeds with the remaining members **only if** quorum + diversity still hold; otherwise it escalates rather than ratifies (fail-closed).
- All votes durably recorded before the decision is returned (no lost ballots).

---

## product-context

Complete requirement bounding — council-svc is part of **the spine**; everything that needs a machine decision ratified routes through it:
- **MAKER decomposition ratification** (SEAM-MAKER) — MAKER proposes a Major→Medium→Mini→Nano breakdown; council ratifies or escalates.
- **Nano-task outcome consensus** (01 §5) — completed Nano-task outputs require K-threshold consensus before the atomic write to ledger.
- **Decision Intelligence Pipeline** (spec 15) — the Debate Engine/Reversibility gate uses the council as its voting substrate; **Type 1 (irreversible) decisions always escalate** to Red Rectangle regardless of vote.
- **5-Pillar Innovation Scorecard** guardrail — sub-threshold scores halt + Red Rectangle.
- **Consumers:** MAKER (03), Decision Intelligence Pipeline (15), Module agents, MARC.AI push-to-publish gating. **Council depends on:** Bedrock/AgentCore (models), rag-svc (grounding, optional), Notification (10, Red Rectangle delivery).
- **Out of scope:** decomposition logic (MAKER), Cynefin classification/debate transcripts (15), committing the result (caller).

---

## diagram

```mermaid
flowchart TB
    Caller[MAKER / Decision Pipeline]

    subgraph council-svc
        API[Vote API — FastAPI]
        Provision[Council Provisioner<br/>diversity check]
        Orchestrator[Council Orchestrator<br/>parallel fan-out]
        Members[Council Members ×N<br/>Strands agents on AgentCore]
        Aggregator[Vote Aggregator<br/>K-threshold + dissent]
        Fallback[Fallback Ladder]
        Report[Decision Report Writer]
    end

    RAG[rag-svc retrieval]
    Bedrock[Bedrock — diverse vendors]
    Notif[Notification Service<br/>Red Rectangle]
    LangSmith[LangSmith + audit store]

    Caller -->|proposal| API --> Orchestrator
    Provision --> Orchestrator
    Orchestrator -. optional grounding .-> RAG
    Orchestrator --> Members --> Bedrock
    Members --> Aggregator
    Aggregator -->|consensus| Report
    Aggregator -->|no consensus| Fallback
    Fallback -->|resolved| Report
    Fallback -->|exhausted / Type 1| Notif
    Report --> LangSmith
    Report -->|ratified / escalated| Caller
```

---

## architecture

| Component | Runtime | Responsibility |
|---|---|---|
| **Vote API** (entry point) | FastAPI on ECS Fargate | Accept proposal, validate, return decision/escalation; idempotent on `(company_id, proposal_id)` |
| **Council Provisioner** | startup + CI check | Resolves the tenant's pinned roster; **fails closed** if <5 members or <3 vendors (G-07/G-13) |
| **Council Orchestrator** | ECS Fargate (stateless) | Optional RAG grounding → parallel fan-out → collect ballots with timeout |
| **Council Members** (×N) | Strands agents on **AgentCore Runtime** via Bedrock | Independent vote + reasoning; pinned `(model, version, prompt_hash, data_fingerprint)` |
| **Vote Aggregator** | in-process | K-threshold tally; collects dissent counter-reasoning; classifies outcome |
| **Fallback Ladder** | in-process | Bounded retries before escalation (see implementation-details) |
| **Decision Report Writer** | in-process | Structured Decision Report → LangSmith + audit store (7-yr); emits events |

> Async path: long-running decision classes use **SQS** (`council-requests`) + a worker variant of the orchestrator, with the decision delivered via callback/event rather than a synchronous response. `[OPEN-ASYNC]` which classes are async vs sync.

---

## api-contract

*How other services interact with council-svc.* Required headers: `X-Company-Id`, `X-User-Id`, `X-User-Role`, `X-Correlation-ID`.

### inbound
```http
POST /v1/council/vote
  body: {
    "proposal_id": "prop-...",            # caller-supplied; idempotency key with company_id
    "decision_class": "decomposition" | "nano_outcome" | "decision" | "publish_gate",
    "reversibility": "type_1" | "type_2",  # type_1 ⇒ always Red Rectangle
    "k_threshold": 4,                       # optional override; default per class
    "proposal": { /* opaque payload the members evaluate */ },
    "grounding": { "use_rag": true, "query_hint": "..." }   # optional
  }
  → 200 {
    "proposal_id": "prop-...", "outcome": "ratified" | "escalated" | "rejected",
    "consensus": { "k": 4, "n": 5, "agree": 4 },
    "ballots": [ { "member_id": "m1", "vote": "approve", "confidence": 0.86,
                   "reasoning": "...", "model_pin": {...} } ],
    "dissent": [ { "member_id": "m4", "counter_reasoning": "..." } ],
    "decision_report_id": "dr-...", "correlation_id": "tx-..."
  }

GET  /v1/council/decisions/{proposal_id}   # idempotent fetch of a recorded decision
GET  /v1/council/roster?company_id=...      # current pinned roster + diversity attestation
```

### outbound dependencies
- **Bedrock / AgentCore** (member inference), **rag-svc** (optional grounding, read-only), **Notification Service** (Red Rectangle), **LangSmith + audit store** (decision reports).

### events (emitted to SQS `council-events`)
| event-type | message | message-destination |
|---|---|---|
| `council.consensus_reached` | `{company_id, proposal_id, decision_class, k, n, decision_report_id}` | caller, audit |
| `council.escalated_red_rectangle` | `{company_id, proposal_id, reason, reasoning_trace_ref, correlation_id}` | **Notification (10)** → human |
| `council.no_consensus` | `{company_id, proposal_id, ballots_summary}` | audit, observability |

---

## multitenancy-model

- **Isolation key:** `company_id`. Roster, prompts, K-threshold, and budgets are per-tenant config.
- **Model pinning per tenant:** the roster is pinned `(model, model_version, system_prompt_hash, training_data_fingerprint)`; upgrades pass the Brier calibration regression suite before promotion (02 §5).
- **Diversity invariant:** ≥5 members, ≥3 vendors per tenant; enforced at provisioning and in CI (fail-closed).
- **Isolation:** grounding requests to rag-svc carry the same tenant context (scoped retrieval); ballots + decision reports stored per `company_id`. Supertenant sees cross-tenant Brier/consensus aggregates (no proposal contents, no PII).

---

## code-interface-contract

*What to build. Python 3.13 + Pydantic v2 + Strands.*

```python
class TenantContext(BaseModel):
    company_id: str; user_id: str
    user_role: Literal["CompanyAdmin","Executive","TeamLead","Contributor"]
    correlation_id: str

DecisionClass = Literal["decomposition","nano_outcome","decision","publish_gate"]
Reversibility = Literal["type_1","type_2"]
Outcome = Literal["ratified","escalated","rejected"]

class ModelPin(BaseModel):
    model: str; model_version: str; system_prompt_hash: str; training_data_fingerprint: str

class Ballot(BaseModel):
    member_id: str; vote: Literal["approve","reject","abstain"]
    confidence: float; reasoning: str; model_pin: ModelPin

class VoteRequest(BaseModel):
    proposal_id: str; decision_class: DecisionClass; reversibility: Reversibility
    k_threshold: int | None; proposal: dict; grounding: GroundingHint | None

class CouncilDecision(BaseModel):
    proposal_id: str; outcome: Outcome
    consensus: ConsensusTally               # k, n, agree
    ballots: list[Ballot]; dissent: list[Dissent]
    decision_report_id: str; correlation_id: str

class CouncilService(Protocol):
    async def vote(self, ctx: TenantContext, req: VoteRequest) -> CouncilDecision: ...
    async def get_decision(self, ctx: TenantContext, proposal_id: str) -> CouncilDecision | None: ...

class CouncilMember(Protocol):              # one Strands agent
    pin: ModelPin
    async def cast(self, ctx, proposal: dict, grounding: list[str]) -> Ballot: ...

class Provisioner(Protocol):
    def resolve_roster(self, company_id: str) -> list[CouncilMember]: ...   # raises if <5 members / <3 vendors
```

---

## implementation-details

*How to do it.*
1. **Provision (fail-closed):** resolve the tenant roster; assert ≥5 members across ≥3 vendors; reject the request (and fail CI) otherwise. Attach `ModelPin` to every member.
2. **Ground (optional):** if `grounding.use_rag`, call rag-svc with tenant context for top-k context; pass the same packed context to **every** member (fairness).
3. **Fan out:** invoke all members in parallel via AgentCore with a per-member timeout; a member that times out counts as `abstain` (does not block the round).
4. **Aggregate:** tally approvals; consensus = approvals ≥ K **and** diversity-of-agreement intact. Require any dissenter to return `counter_reasoning`; record it.
5. **Fallback ladder (bounded)** on no-consensus: **tier 1** — re-prompt with the dissent counter-reasoning surfaced to all members (one re-vote); **tier 2** — add a pinned tiebreaker member from a not-yet-represented vendor and re-tally; **tier 3** — **escalate Red Rectangle**. `type_1` proposals **skip straight to escalation** regardless of vote.
6. **Decide + record:** write the Structured Decision Report (ballots, dissent, tally, model pins, grounding refs, Cynefin/reversibility tags if supplied) to LangSmith + audit store **before** returning; emit the matching event. Idempotency: persist by `(company_id, proposal_id)`; a repeat call returns the stored decision.

> `[OPEN-FALLBACK]` Exact tier bounds + which decision classes permit tier-2 expansion vs immediate escalation — confirm with MAKER (03) / Decision Pipeline (15) owners. `// TODO(OPEN-FALLBACK)`

---

## logging-pattern

Default structured-JSON fields on every line: `company_id`, `correlation_id`, `service: "council-svc"`, `operation`, `proposal_id`, `decision_class`, `duration_ms`. **PII/PHI restriction:** never log raw proposal payloads or grounding text — log ids, hashes, vote tallies, confidences, and model pins only.

- **info** — vote received, roster resolved (with diversity attestation), consensus reached (k/n), report written.
- **warn** — member timeout/abstain, fallback tier entered, budget threshold approaching, below-threshold confidence.
- **error** — diversity invariant violated (fail-closed), Bedrock/AgentCore failure, decision-report write failed, escalation delivery failed.
- **audit** — every ballot + decision report (immutable, 7-yr) — to the audit store, not stdout.

---

## project-folder-structure

```
council-svc/
├── app/
│   ├── main.py                       # FastAPI app + routers
│   ├── config.py                     # per-tenant roster/K/budget resolution
│   ├── api/
│   │   ├── vote.py                   # POST /v1/council/vote
│   │   └── decisions.py              # GET decisions / roster
│   ├── core/
│   │   ├── tenant_context.py         # header binding
│   │   └── idempotency.py            # (company_id, proposal_id)
│   ├── services/
│   │   ├── orchestrator.py           # fan-out + timeouts
│   │   ├── aggregator.py             # K-threshold + dissent
│   │   ├── fallback.py               # bounded ladder + escalation
│   │   └── provisioner.py            # diversity check + model pinning
│   ├── members/
│   │   ├── member.py                 # Strands agent wrapper
│   │   └── roster.py                 # tenant roster config
│   ├── adapters/
│   │   ├── bedrock_agentcore.py      # member inference
│   │   ├── rag_client.py             # optional grounding (read-only)
│   │   ├── notification_client.py    # Red Rectangle emit
│   │   ├── decision_report.py        # LangSmith + audit store
│   │   └── events_sqs.py             # council.* emitter
│   └── models/
│       └── schemas.py
├── tests/                            # incl. diversity fail-closed + Type-1 escalation
├── Dockerfile
├── pyproject.toml                    # uv-managed
└── README.md
```

---

## deployment-steps

*Cross-file: stack = `02-tech-stack-spec.md` §5 (Bedrock/AgentCore/Strands); consensus/audit = `01-architecture-spec.md` §5/§8.2.*
1. Define per-tenant council roster config (≥5 members, ≥3 vendors) in Parameter Store / Secrets Manager; CI validates diversity before deploy (fail closed).
2. Provision AgentCore runtimes for each pinned member; grant Bedrock invoke per vendor/model.
3. Provision SQS `council-requests` (async classes) + `council-events` + DLQs; wire `council.escalated_red_rectangle` into the **Notification Service** (10) — register the event type there.
4. Configure LangSmith project + audit-store retention (7 yr).
5. Build + sign image (cosign) → ECR → deploy Vote API + orchestrator/worker to ECS Fargate; health checks. Local dev: Docker Compose with Bedrock stubs (deterministic fake members for K-threshold tests) + SQS emulation.
6. **Gates:** diversity misconfig fails CI; Type-1 proposal always escalates; ≥99% consensus + ≤1% correct escalation on the calibration fixture (AC-2).

---

## error-handling-retries

| Failure | Behavior |
|---|---|
| Roster <5 members or <3 vendors | **Fail closed** — reject request, fail CI; ERROR (never vote with a non-diverse council) |
| Member timeout | Counts as `abstain`; round proceeds **iff** quorum + diversity still hold, else escalate (fail-closed) |
| Bedrock/AgentCore transient error | Retry per member w/ backoff; on exhaustion treat as abstain |
| No consensus after fallback ladder | Escalate Red Rectangle; outcome `escalated`; record report |
| Type-1 (irreversible) proposal | Always escalate regardless of vote (hard rule) |
| Decision-report write failure | Retry 3×; on exhaustion **do not return ratified** — fail the request (no unaudited decisions) |
| Escalation delivery failure | Retry; persist a pending-escalation record; alert SRE (a dropped Red Rectangle is a P1) |
| Duplicate `(company_id, proposal_id)` | Return the recorded decision (idempotent); do not re-vote |
| Per-tenant budget exceeded | Circuit breaker; reject with `quota_exceeded`; alert |
| Async poison message | DLQ (maxReceiveCount 5); redrive supported |

**Acceptance gate:** non-diverse council never votes (fail-closed); Type-1 always escalates; consensus ≥99% / correct-escalation ≤1% on the calibration fixture; every decision has an immutable Structured Decision Report before the result is returned.
