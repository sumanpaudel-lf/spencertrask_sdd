# MAKER Execution Engine — `maker-svc`

> **Component-architecture spec.** Follows the uniform service template (`specs/template/component-architecture-template.md`).
> **New spec (03).** The LLM Council spec (`llm-council/specs.md`) names this as its primary caller and the owner of **decomposition**; the seam is marked `SEAM-MAKER`. This service owns the **recursive Major→Medium→Mini→Nano decomposition**; council-svc owns **voting/consensus**.
> **Owner:** Suman / Leapfrog.
> **PRD source:** §3 (The MAKER Execution Engine — §3.1 recursive taxonomy, §3.2 decomposition/voting/escalation, §3.4 Blockbuster scoring guardrail). Reference books: *Blockbusters* (Gary Lynn — decision guardrail) and *The Entrepreneur's Manual* (Richard White — operating playbook).
>
> **Markers:** `[RECONCILE-NN]` = real conflict, human decision. `[OPEN-NN]` = undecided design point.

---

## name

`maker` (a.k.a. `maker-svc`, the MAKER engine). **MAKER** = **M**aximal agentic decomposition, **K**-threshold voting, **E**scalation via **R**ed Rectangle.

---

## overview

The MAKER engine is ST3's **recursive decomposition engine**. Given a venture (company profile + goals + optional pitch deck) it produces a **Venture Graph**: a tree of milestones decomposed **Major (X.0) → Medium (X.X) → Mini (X.X.X) → Nano (X.X.X.X)**, each node carrying measurable success criteria, a Relative Value Index (RVI), effort/risk estimates, dependency hints, and a **Red Rectangle** flag when the node is a human-only decision.

Decomposition is performed by a **swarm of tier-specialized subagents** (Strands agents on Bedrock), fanned out across sibling branches in parallel. Every decomposition is grounded in two distilled reference briefs — the *Blockbusters* five-practice guardrail and the *Entrepreneur's Manual* operating playbook — injected into each agent's system prompt. A lightweight **validator (critic)** pass prunes redundant/off-strategy nodes and marks human-only decisions; in production this pass is replaced/augmented by the full K-threshold **council-svc** vote (`SEAM-MAKER`).

It is **not** the voting primitive (that is `council-svc`) and **not** the Decision Intelligence Pipeline — it is the engine that *produces* the work breakdown those services ratify.

---

## implemented (v0.1 — real Bedrock, demo build)

The running implementation in `services/maker-svc/` (host + real AWS, acct 630766082694) is:

- **Subagent swarm (Strands `Agent` + Bedrock structured output):** one tier-specialized decomposer per level. **Major** uses **Claude Sonnet 4.6** (`us.anthropic.claude-sonnet-4-6`) for strategic quality; **Medium/Mini/Nano** use **Claude Haiku 4.5** (`us.anthropic.claude-haiku-4-5-20251001-v1:0`) for speed/cost on the high-fan-out tiers. Each agent returns a Pydantic-validated `Decomposition` via Strands structured output.
- **Validator (critic) pass:** **Claude Sonnet 4.6** reviews each parent's proposed children — drops redundant/non-atomic/off-strategy nodes and flags human-only decisions as **Red Rectangle**. Fail-open (a validator error keeps all drafts; an all-reject verdict is distrusted). This stands in for the full K-threshold vote in the basic build.
- **Knowledge grounding:** the two books (~1.2 MB) are distilled **once** by `scripts/summarize_books.py` (map-reduce over Bedrock Haiku) into compact briefs at `app/knowledge/*.summary.md`; the briefs — never the raw books — are injected into every decomposer/validator system prompt.
- **Fan-out:** tiers expand breadth-first; all parents at a level are decomposed **in parallel** via a bounded thread pool (`max_workers=8`). Runs inside FastAPI via `run_in_threadpool` so the event loop stays free.
- **Red Rectangle:** nodes that are irreversible (Type-1), legal/regulatory/IP, business-model/product pivots, key hiring/firing/comp, funding go/no-go, or would fail a Blockbuster pillar are flagged `red_rectangle=true` with a reason. Verified live: FDA 510(k) clearance and Series A go/no-go both flagged.
- **Endpoint:** `POST /v1/maker/decompose` → a `VentureGraph` (nested `nodes` + `stats`); `GET /api/v1/health` (models + loaded knowledge). Header `X-Company-Id` (+ optional `X-Correlation-ID`).
- **AgentCore parity:** `agentcore_app.py` wraps the **same** `build_graph` orchestration behind a `BedrockAgentCoreApp` entrypoint, so the identical agent logic runs in-process (local) or deployed to **Bedrock AgentCore Runtime** (CodeBuild ARM64 — no local Docker required).
- Verified e2e on real Bedrock: Tearscan (seed medtech) decomposed Major→Medium→Mini→Nano with dotted ids, per-node RVI/hours/risk/success-criteria, validator pruning, and correct Red Rectangle escalation.

Deferred/prod: full K-threshold ratification via **council-svc** (replaces the local validator); persistence of the Venture Graph (DynamoDB); RAG-grounded decomposition via **rag-svc** for company-specific documents beyond the pitch deck; 944-library Blockbuster scorecard scoring; RVI ledger + dependency-graph edges as first-class objects; async job API for deep (large-cap) runs.

---

## functional-requirement

*What this service must do technically. **No side effects to another component's architecture:** maker-svc reads grounding briefs (static) + optional pitch-deck/RAG context (read-only), invokes models via Bedrock/AgentCore, and returns a Venture Graph. It does not commit the graph, mutate the ledger, or write another service's data — persistence/ratification are the caller's / council's responsibility.*

| ID | Requirement | Source |
|----|-------------|--------|
| FR-MAKER-01 | Accept a venture (company profile, goals, optional pitch deck) and return a Venture Graph | PRD §3.1 |
| FR-MAKER-02 | Recursively decompose **Major → Medium → Mini → Nano**; each node has an owner surface per tier | PRD §3.1 |
| FR-MAKER-03 | Each node carries measurable **success criteria**, **RVI**, **est. effort**, **risk**, and dependency hints | PRD §3.2 |
| FR-MAKER-04 | Ground every decomposition in the *Blockbusters* + *Entrepreneur's Manual* briefs | PRD §3.4, books |
| FR-MAKER-05 | Fan out sibling branches in parallel (bounded concurrency); depth + per-tier caps configurable | new |
| FR-MAKER-06 | Run a validation/critic pass per tier (prune + escalate); replaceable by K-threshold council vote | SEAM-MAKER |
| FR-MAKER-07 | Flag **Red Rectangle** for human-only decisions (Type-1/legal/pivot/hiring/funding/sub-threshold pillar) | PRD §3.2.1 |
| FR-MAKER-08 | Same agent logic deployable to **AgentCore Runtime** and runnable in-process | 02 §5 |
| FR-MAKER-09 | Tenant-scoped by `company_id`; correlation id on every request/log | new |

---

## non-functional-requirement

### scaling
- **NFR-MAKER-01** A full 4-tier run at demo caps (≈3 Major / 6 Medium / 12 Mini / 36 Nano) completes in **~2–3 min** synchronously; larger caps go **async** (`[OPEN-ASYNC]` job API). Parallelism is bounded (`max_workers`) to stay under Bedrock throttling on a single account.
- Decomposers are stateless; horizontally scalable on ECS Fargate / AgentCore Runtime. Per-tenant concurrency caps prevent one tenant exhausting Bedrock quota.

### security
- Tenant-scoped requests; grounding briefs are non-sensitive distilled text (no PII). Pitch-deck text is treated as tenant data — never logged. Red Rectangle is a hard guardrail: no irreversible node is presented as auto-executable.

### reliability
- **NFR-MAKER-02** Fail-open validator: a critic error or an implausible all-reject verdict never sinks a decomposition (keeps drafts). A tier that yields zero Majors fails loud (`decomposition_failed`, 502).
- Structured output is Pydantic-validated at the tool boundary; the model retries on schema mismatch (Strands).

---

## product-context

maker-svc is the **generative half of the spine** — it produces the work breakdown the rest of the platform executes and ratifies:
- **Council ratification** (`SEAM-MAKER`) — MAKER proposes a Major→Medium→Mini→Nano breakdown; **council-svc** ratifies each decomposition via K-threshold vote or escalates. In v0.1 the local validator stands in.
- **Red Rectangle** (PRD §3.2.1) — human-only nodes are flagged for Operator confirmation; delivery is the **Notification Service**'s job.
- **Blockbuster guardrail** (PRD §3.4) — decompositions are grounded in the five-practice brief; sub-threshold pillars flag Red Rectangle. Full 944-library scoring is deferred.
- **Consumers:** the Planning System / Four-View Backbone (renders the Venture Graph across Views 1–4), council-svc (ratification), the RVI ledger (effort/value rollups). **Depends on:** Bedrock/AgentCore (models), rag-svc (optional doc grounding), file-svc (pitch-deck fetch by asset id).
- **Out of scope:** voting/consensus (council), committing/persisting the graph (caller), Cynefin/debate (Decision Pipeline), ledger math.

---

## diagram

```mermaid
flowchart TB
    Caller[Planning System / Frontend]

    subgraph maker-svc
        API[Decompose API — FastAPI]
        Orchestrator[MAKER Orchestrator<br/>breadth-first parallel fan-out]
        Knowledge[Knowledge Briefs<br/>Blockbusters + E-Manual]
        Major[Major Decomposer<br/>Sonnet 4.6]
        Workers[Medium/Mini/Nano Decomposers<br/>Haiku 4.5 ×N parallel]
        Validator[Validator / Critic<br/>Sonnet 4.6 — stands in for K-vote]
        Assembler[Graph Assembler<br/>dotted ids + stats + RR]
    end

    Bedrock[Bedrock — Sonnet 4.6 / Haiku 4.5]
    Council[council-svc — K-threshold vote]
    RAG[rag-svc grounding]
    File[file-svc — pitch deck]

    Caller -->|company + goals + deck| API --> Orchestrator
    Orchestrator -. optional .-> File
    Orchestrator -. optional .-> RAG
    Knowledge --> Major & Workers & Validator
    Orchestrator --> Major --> Bedrock
    Orchestrator --> Workers --> Bedrock
    Major --> Validator
    Workers --> Validator
    Validator -. prod: replace with .-> Council
    Validator --> Assembler
    Assembler -->|Venture Graph| Caller
```

---

## architecture

| Component | Runtime | Responsibility |
|---|---|---|
| **Decompose API** (entry point) | FastAPI on ECS Fargate | Accept venture, bind tenant context, return Venture Graph; runs orchestration in a threadpool |
| **MAKER Orchestrator** | in-process (threaded) | Breadth-first tier expansion; parallel fan-out across sibling parents; dotted-id assignment; stats |
| **Tier Decomposers** (×4) | Strands agents on **AgentCore Runtime** via Bedrock | Tier-specialized structured decomposition (Major=Sonnet, workers=Haiku) |
| **Validator / Critic** | Strands agent (Sonnet) | Prune redundant/off-strategy children; flag Red Rectangle. **Prod:** delegate to council-svc (`SEAM-MAKER`) |
| **Knowledge Briefs** | static assets + `lru_cache` | Distilled *Blockbusters* + *Entrepreneur's Manual* briefs injected into agent prompts |
| **Graph Assembler** | in-process | ChildDraft → Node, dotted ids, owner-per-tier, leaf-only effort rollup, Red Rectangle count |

> Async path: large-cap / deep runs use a job API (`[OPEN-ASYNC]`) — submit → poll — rather than a synchronous response.

---

## api-contract

*How other services interact with maker-svc.* Headers: `X-Company-Id` (required in prod), `X-Correlation-ID` (optional).

### inbound
```http
POST /v1/maker/decompose
  body: {
    "company": {
      "name": "Tearscan",
      "description": "AI tear-film diagnostics device ...",
      "industry": "Medical devices", "stage": "seed",
      "goals": ["FDA 510(k)", "3 pilot clinics", "Series A"]
    },
    "pitch_deck_asset_id": "01H...",     # optional — file-svc asset id (fetched + parsed)
    "pitch_deck_text": "...",            # optional — pre-extracted deck text (bypasses fetch)
    "config": {
      "depth": "major|medium|mini|nano", # deepest tier to generate (default nano)
      "max_major": 3, "max_medium_per_major": 2,
      "max_mini_per_medium": 2, "max_nano_per_mini": 3,   # optional caps
      "validate_tiers": true             # run critic pass (default true)
    }
  }
  → 200 VentureGraph {
    "company": "Tearscan", "correlation_id": "tx-...",
    "generated_tiers": ["major","medium","mini","nano"],
    "nodes": [ Node { id, tier, owner, title, description,
                      success_criteria[], rvi, est_hours, risk,
                      red_rectangle, red_rectangle_reason, blockbuster_alignment,
                      dependencies[], children[] } ],
    "stats": { counts{major,medium,mini,nano}, total_nodes,
               total_est_hours, red_rectangle_count, deepest_tier },
    "knowledge_sources": [...], "notes": [...]
  }

GET /api/v1/health   # status, models, loaded knowledge briefs
```

### outbound dependencies
- **Bedrock / AgentCore** (decomposer + validator inference), **file-svc** (pitch-deck fetch by asset id, optional), **rag-svc** (document grounding, optional, read-only), **council-svc** (K-threshold ratification — prod, `SEAM-MAKER`).

### events (prod)
| event-type | message | destination |
|---|---|---|
| `maker.graph_produced` | `{company_id, correlation_id, counts, red_rectangle_count}` | Planning System, audit |
| `maker.red_rectangle` | `{company_id, node_id, reason, correlation_id}` | **Notification (10)** → human |

---

## multitenancy-model

- **Isolation key:** `company_id`. Every request is tenant-scoped; correlation id propagated to logs.
- Grounding briefs are shared, non-sensitive reference text. Pitch-deck text + generated graph are tenant data (never logged; persisted per `company_id` by the caller).
- Per-tenant concurrency / budget caps on Bedrock invocation (`[OPEN-BUDGET]`).

---

## code-interface-contract

*What to build. Python 3.11+ · Pydantic v2 · Strands.* (See `app/models/schemas.py`.)

```python
class Tier(str, Enum): major; medium; mini; nano

class Company(BaseModel):
    name: str; description: str
    industry: str | None; stage: str | None; goals: list[str]

class DecomposeConfig(BaseModel):
    depth: Tier = Tier.nano
    max_major | max_medium_per_major | max_mini_per_medium | max_nano_per_mini: int | None
    validate_tiers: bool = True

class DecomposeRequest(BaseModel):
    company: Company
    pitch_deck_asset_id: str | None; pitch_deck_text: str | None
    config: DecomposeConfig

class Node(BaseModel):
    id: str; tier: Tier; owner: str; title: str; description: str
    success_criteria: list[str]; rvi: float; est_hours: float; risk: Risk
    red_rectangle: bool; red_rectangle_reason: str | None
    blockbuster_alignment: str | None; dependencies: list[str]; children: list[Node]

class VentureGraph(BaseModel):
    company: str; correlation_id: str; generated_tiers: list[Tier]
    nodes: list[Node]; stats: GraphStats
    knowledge_sources: list[str]; notes: list[str]

# agent boundary (Strands structured output)
def decompose(company_ctx, parent_line, tier, cap) -> list[ChildDraft]: ...
def validate(company_ctx, parent_line, tier, children) -> ValidatorVerdict: ...
def build_graph(req: DecomposeRequest, correlation_id: str) -> VentureGraph: ...
```

---

## implementation-details

*How to do it.*
1. **Context pack:** build the venture context string (company + goals + truncated pitch-deck text). Load the two knowledge briefs (cached).
2. **Majors (root):** the Major decomposer (Sonnet) proposes up to `max_major` strategic outcomes from the venture context + briefs; validator prunes/escalates. Assign ids `1..N`.
3. **Breadth-first fan-out:** for each subsequent tier (Medium→Mini→Nano, up to `config.depth`), decompose **all** parents at that level **in parallel** (thread pool, `max_workers`). Each parent → up to its tier cap children; validator pass per parent. Assign dotted ids `parent.id + "." + i`.
4. **Validator (stands in for K-vote):** keep the approved subset, mark escalations Red Rectangle. **Fail-open** — never let the critic sink a decomposition.
5. **Assemble:** ChildDraft → Node (tier owner per PRD §3.1); compute stats (leaf-only effort rollup to avoid double-counting parents; Red Rectangle count; deepest tier).
6. **Return** the Venture Graph. Prod: emit `maker.graph_produced`; route each Red Rectangle to Notification; submit each decomposition to council-svc for ratification.

> `[OPEN-DEPTH]` Default demo depth = nano with small caps. Live UX for large graphs should move to the async job API. `[OPEN-KVOTE]` Exact hand-off to council-svc (per-tier vs per-graph ratification granularity) — confirm with council (spec) owner.

---

## logging-pattern

Structured-JSON fields: `service: "maker-svc"`, `company_id`, `correlation_id`, `operation`, `tier`, `node_id`, `count`, `duration_ms`. **PII restriction:** never log raw company descriptions or pitch-deck text — ids/tier/counts/timings only.

- **info** — decompose received, per-tier node counts, graph produced (total nodes + duration).
- **warn** — validator failed (kept drafts), tier produced fewer than cap, Bedrock retry.
- **error** — zero Majors (`decomposition_failed`), Bedrock/AgentCore failure.

---

## project-folder-structure

```
maker-svc/
├── app/
│   ├── main.py                     # FastAPI app + routers + error handler
│   ├── config.py                   # models, caps, concurrency (MKR_ env)
│   ├── api/
│   │   ├── health.py               # GET /api/v1/health
│   │   └── decompose.py            # POST /v1/maker/decompose
│   ├── core/
│   │   ├── errors.py               # MakerError / ValidationError / DecompositionError
│   │   ├── logging.py              # structured JSON logs
│   │   └── tenant_context.py       # X-Company-Id binding
│   ├── agents/
│   │   ├── llm.py                  # BedrockModel factory (per role)
│   │   ├── knowledge.py            # load cached book briefs
│   │   ├── decomposer.py           # tier decomposers + validator (Strands structured output)
│   │   └── orchestrator.py         # breadth-first parallel fan-out + assembly
│   ├── models/schemas.py           # wire + agent schemas
│   └── knowledge/                  # generated briefs (blockbusters, entrepreneurs_manual)
├── scripts/summarize_books.py      # one-time: distill the two books → briefs
├── agentcore_app.py                # Bedrock AgentCore Runtime entrypoint (same build_graph)
├── pyproject.toml                  # uv-managed
└── README.md
```

---

## deployment-steps

*Stack = `02-tech-stack-spec.md` §5 (Bedrock/AgentCore/Strands).*
1. Generate knowledge briefs once: `uv run python scripts/summarize_books.py` (commits `app/knowledge/*.summary.md`).
2. Grant Bedrock invoke for Sonnet 4.6 + Haiku 4.5 (us-east-1 inference profiles).
3. **AgentCore:** `uv run agentcore configure --entrypoint agentcore_app.py --name maker_engine` → `uv run agentcore launch` (CodeBuild ARM64 → ECR → AgentCore Runtime). Local: `uv run uvicorn app.main:app --port 8083`.
4. Prod: wire `maker.red_rectangle` → Notification Service; register council-svc ratification hand-off; persist Venture Graph (DynamoDB).
5. **Gates:** 4-tier decomposition produces a well-formed Venture Graph with dotted ids on the reference fixture; Type-1 nodes (funding/regulatory) always flagged Red Rectangle; validator fail-open verified.

---

## error-handling-retries

| Failure | Behavior |
|---|---|
| Zero Majors produced | **Fail loud** — `decomposition_failed` (502); never return an empty graph |
| Validator error / all-reject verdict | **Fail-open** — keep the decomposer's drafts (distrust an implausible critic) |
| Bedrock transient error | Strands retries the invocation; structured-output schema mismatch retried by the model |
| Sibling branch failure (one parent) | Isolated to that branch; other branches still populate (thread pool) |
| Pitch-deck fetch/parse failure | Proceed without the deck (log warn); decomposition still runs on company profile |
| Deep run exceeds sync budget | Move to async job API (`[OPEN-ASYNC]`) |

**Acceptance gate:** a venture in → a well-formed Major→Medium→Mini→Nano Venture Graph out, each node with success criteria/RVI/effort/risk; human-only nodes flagged Red Rectangle; grounded in the two reference briefs; identical logic runs in-process and on AgentCore Runtime.
