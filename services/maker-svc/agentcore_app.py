"""Bedrock AgentCore Runtime entrypoint for the MAKER engine.

Wraps the exact same `build_graph` orchestration used by the FastAPI service, so the agent logic is
identical whether it runs in-process (local demo, `app.main`) or deployed to AgentCore Runtime.

Deploy (no local Docker needed — uses CodeBuild ARM64):
    cd services/maker-svc
    uv run agentcore configure --entrypoint agentcore_app.py --name maker_engine
    uv run agentcore launch            # add --local to smoke-test in a local container first

Invoke once deployed:
    uv run agentcore invoke '{"company": {"name": "...", "description": "..."}}'

Payload = a DecomposeRequest JSON body (optionally with a top-level "correlation_id").
Returns  = a VentureGraph JSON.
"""

from __future__ import annotations

import uuid

from bedrock_agentcore import BedrockAgentCoreApp

from app.agents.orchestrator import build_graph
from app.models.schemas import DecomposeRequest

app = BedrockAgentCoreApp()


@app.entrypoint
def invoke(payload: dict) -> dict:
    correlation_id = str(payload.get("correlation_id") or uuid.uuid4())
    req = DecomposeRequest.model_validate(payload)
    graph = build_graph(req, correlation_id)
    return graph.model_dump(mode="json")


if __name__ == "__main__":
    app.run()
