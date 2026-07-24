# orchestrator-svc — ST3 venture-planning pipeline (:8084)

Wires the four previously-isolated ST3 services into **one cohesive, grounded pipeline**. A single
`POST /v1/pipeline/run` runs a venture from raw pitch deck to a ratified/escalated/rejected board
decision, returning a stage-by-stage trace.

```
POST /v1/pipeline/run  (JSON body)
        │
  1. file-svc     download the pre-uploaded pitch deck by asset_id (storage round-trip)
        │           └─ the deck is uploaded to file-svc *by an upstream service*; the body just references its asset_id
  2. rag-svc      ingest-file (LiteParse→Titan→Qdrant), then query for a grounded venture summary
        │           └─ the RAG answer becomes MAKER's deck context; RAG chunks feed council grounding
  3. maker-svc    decompose the venture → Major→Medium→Mini→Nano VentureGraph (with Red Rectangles)
        │
  4. council-svc  one aggregate go/no-go vote (K-of-N members + Opus judge), grounded in RAG context
        │
        ▼
   PipelineTrace  { stages[], final_outcome, venture_graph_stats, council_decision }
```

Every stage is timed and **fault-isolated**: an upstream failure records an `error`/`skipped` stage
and the pipeline still returns HTTP 200 with a readable trace (a demo never hard-fails on one hop).

## Run

```bash
source ~/st3-aws.env                 # AWS creds (Bedrock + S3 + DynamoDB)
docker compose -f ../docker-compose.yml up -d   # Qdrant :6333 (RAG vectors)

bash demo.sh start      # boot file(8080) rag(8081) council(8082) maker(8083) orch(8084)
bash demo.sh health
bash demo.sh run        # full pipeline against the Tearscan deck → stage trace (~2-3 min)
bash demo.sh stop
```

Swagger UI ("Try it out"): http://localhost:8084/docs

## Endpoint

`POST /v1/pipeline/run` — **JSON body** (`application/json`). The pitch deck is uploaded to
file-svc *beforehand by an upstream service*; the body only references it via
`options.pitch_deck_asset_id`.

```json
{
  "company": {
    "name": "Tearscan",
    "description": "FDA-cleared handheld ocular diagnostics platform",
    "industry": "medical devices / diagnostics",
    "stage": "series-a",
    "goals": ["Close an 11.9M USD Series A", "scale manufacturing"]
  },
  "options": {
    "depth": "mini",
    "validate_tiers": true,
    "grounding_query": null,
    "max_context_chunks": 5,
    "reversibility": "type_2",
    "k_threshold": null,
    "pitch_deck_asset_id": "01KY6P6ACX4E9R5PYGFT40X8S6",
    "pitch_deck_text": null
  }
}
```

| field | required | notes |
|---|---|---|
| `company.name` | ✅ | venture name |
| `company.description` | ✅ | what it does |
| `company.industry`, `company.stage` | ❌ | e.g. `series-a` |
| `company.goals` | ❌ | array of strings |
| `options.depth` | ❌ | MAKER depth: `major`\|`medium`\|`mini`\|`nano` (default `mini`) |
| `options.validate_tiers` | ❌ | run MAKER's per-tier critic (default true) |
| `options.grounding_query` | ❌ | question posed to RAG (defaults to a venture-summary prompt) |
| `options.max_context_chunks` | ❌ | RAG chunks to retrieve (default 5) |
| `options.reversibility` | ❌ | `type_2` (default) or `type_1` (forces council escalation) |
| `options.k_threshold` | ❌ | council approval threshold override |
| `options.pitch_deck_asset_id` | ❌ | file-svc asset to download + ground (uploaded upstream) |
| `options.pitch_deck_text` | ❌ | pre-extracted deck text (used directly, skips file download) |

Headers: `X-Company-Id` (required), `X-User-Id`, `X-User-Role`, `X-Correlation-Id`. Missing
identity falls back to `founder` / `Executive` so the identity-gated downstream services accept the
forwarded calls.

## Config (env)

`FILE_SVC_URL`, `RAG_SVC_URL`, `COUNCIL_SVC_URL`, `MAKER_SVC_URL` (base URLs),
`FILE_ADMIN_KEY` (file-svc `X-Admin-Key`), and per-service timeouts
(`MAKER_TIMEOUT` defaults to 900s — a deep decomposition runs minutes). See `app/config.py`.
