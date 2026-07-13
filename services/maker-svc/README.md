# MAKER Execution Engine — `maker-svc`

ST3's **recursive decomposition engine**. Feed it a venture (company profile + goals + optional
pitch deck) and it returns a **Venture Graph** — a tree decomposed **Major → Medium → Mini → Nano**,
every node with measurable success criteria, a Relative Value Index (RVI), effort/risk estimates, and
a **Red Rectangle** flag when the node is a human-only decision.

**MAKER** = **M**aximal agentic decomposition · **K**-threshold voting · **E**scalation via **R**ed Rectangle.

Spec: [`specs/component-architecture/maker/specs.md`](../../specs/component-architecture/maker/specs.md).

## How it works

- A **swarm of tier-specialized subagents** (Strands `Agent` + Bedrock structured output) decomposes
  one tier at a time, fanning out across **all sibling branches in parallel** (bounded thread pool).
  - **Major** → Claude **Sonnet 4.6** (strategic quality)
  - **Medium / Mini / Nano** → Claude **Haiku 4.5** (fast, cheap, high fan-out)
- A **validator (critic)** pass (Sonnet 4.6) prunes redundant/off-strategy nodes and flags human-only
  decisions. *In production this is replaced/augmented by the full K-threshold vote in `council-svc`.*
- Every decomposition is grounded in two distilled reference briefs — **Blockbusters** (Gary Lynn, the
  decision guardrail) and **The Entrepreneur's Manual** (Richard White, the operating playbook). The
  full ~1.2 MB of books is distilled **once** into compact briefs and injected into agent prompts.
- The **same agent logic** (`build_graph`) runs in-process behind FastAPI *and* deploys to **Bedrock
  AgentCore Runtime** via `agentcore_app.py`.

## Run (local)

```bash
cd services/maker-svc
# AWS creds (Bedrock: Sonnet 4.6 + Haiku 4.5, us-east-1) live in .env (gitignored)
set -a && . ./.env && set +a

# one-time: distill the two books into app/knowledge/*.summary.md
uv run python scripts/summarize_books.py

# serve
PYTHONPATH=$PWD uv run uvicorn app.main:app --host 0.0.0.0 --port 8083
# → http://localhost:8083/docs

# or drive the whole thing:
bash demo.sh start        # boot on :8083
bash demo.sh health
bash demo.sh decompose    # POST a sample venture, pretty-print the Venture Graph
bash demo.sh stop
```

## API

```http
POST /v1/maker/decompose        # header: X-Company-Id
  { "company": { "name", "description", "industry", "stage", "goals"[] },
    "pitch_deck_text": "...",              # or "pitch_deck_asset_id" (file-svc)
    "config": { "depth": "nano", "validate_tiers": true,
                "max_major": 3, "max_medium_per_major": 2,
                "max_mini_per_medium": 2, "max_nano_per_mini": 3 } }
  → VentureGraph { nodes[ Major → Medium → Mini → Nano ], stats, notes }

GET  /api/v1/health             # models + loaded knowledge briefs
```

`depth` picks the deepest tier (`major|medium|mini|nano`). A full `nano` run at default caps is
~36 nodes in ~2 min (synchronous). Larger caps should move to an async job API.

## Deploy to Bedrock AgentCore Runtime

Same code, no local Docker (uses CodeBuild ARM64):

```bash
cd services/maker-svc
uv run agentcore configure --entrypoint agentcore_app.py --name maker_engine
uv run agentcore launch
uv run agentcore invoke '{"company": {"name": "Tearscan", "description": "AI tear diagnostics"}}'
```

## Layout

```
app/
  main.py            FastAPI app + error handler
  config.py          models, caps, concurrency (MKR_ env)
  api/               health · decompose
  core/              errors · logging · tenant_context
  agents/
    llm.py           BedrockModel factory (per role)
    knowledge.py     load cached book briefs
    decomposer.py    tier decomposers + validator (Strands)
    orchestrator.py  breadth-first parallel fan-out + assembly
  models/schemas.py  wire + agent schemas
  knowledge/         generated briefs
scripts/summarize_books.py   one-time book distillation
agentcore_app.py     AgentCore Runtime entrypoint (same build_graph)
```
