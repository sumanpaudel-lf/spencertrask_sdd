# council-svc

Multi-model decision council on AWS Bedrock.
Spec: [`specs/component-architecture/llm-council/specs.md`](../../specs/component-architecture/llm-council/specs.md).

**Flow:** a proposal is evaluated in parallel by three diverse Bedrock members —
**Amazon Nova Pro**, **Claude Haiku 4.5**, **Claude Sonnet 4.6** (low effort) — each returning a
`{vote, confidence, reasoning}` ballot; **Claude Opus 4.6** presides as the **judge**, weighing the
ballots and dissent into a final verdict. K-threshold tally + judge; **Type-1 (irreversible)
proposals always escalate** to a human (Red Rectangle). Decisions are persisted to **DynamoDB**
(`council-decisions`, `PK=company_id`, `SK=proposal_id`) and are idempotent on `(company_id, proposal_id)`.

## Run
```bash
export AWS_ACCESS_KEY_ID=...  AWS_SECRET_ACCESS_KEY=...  AWS_SESSION_TOKEN=...
uv run uvicorn app.main:app --port 8082   # uses real AWS DynamoDB + Bedrock; table auto-created
```
Health: `GET /health` → `{"status":"healthy","details":{"dynamodb":"ok"}}`. Docs: `/docs`.

## API  (headers: `X-Company-Id`, `X-User-Id`, `X-User-Role`)
| Method | Path | Body |
|---|---|---|
| POST | `/v1/council/vote` | JSON: `{proposal_id, proposal, reversibility, decision_class, k_threshold, grounding[]}` |
| GET | `/v1/council/roster` | — (members + judge + diversity attestation) |
| GET | `/v1/council/decisions/{proposal_id}` | — |

Vote returns: `outcome`, `consensus{k,n,agree}`, member `ballots[]` (model + vote + reasoning),
`dissent[]`, `judge{model, outcome, rationale}`, `decision_report_id`. Full param tables in
[`../RUNBOOK.md`](../RUNBOOK.md).

## Config (`.env`)
`AWS_REGION`, `DYNAMO_TABLE` (`council-decisions`), `BOOTSTRAP_RESOURCES=true`.
Set `DYNAMO_ENDPOINT_URL` (+ dummy creds) to run against dynamodb-local offline.
Roster / judge model ids are in `app/members/roster.py` and `app/config.py`.
