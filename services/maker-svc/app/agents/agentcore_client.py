"""Adapter that invokes the deployed Bedrock AgentCore Runtime (data plane).

When the service runs in AgentCore-delegation mode, the decompose endpoint calls this instead of
running `build_graph` in-process — so the request flows through the AgentCore Runtime (which then
calls Bedrock), and the AgentCore console shows the invocation. The runtime returns a VentureGraph
JSON produced by the *same* orchestration code (`agentcore_app.py` wraps `build_graph`).
"""

from __future__ import annotations

import functools
import json
import logging

import boto3
from botocore.config import Config

from ..config import settings

log = logging.getLogger("maker.agentcore")


@functools.lru_cache(maxsize=1)
def _client():
    # A full nano decomposition can run ~2-3 min inside the runtime; botocore's default 60s read
    # timeout would abort it. Extend the read timeout and disable retries (a slow-but-successful
    # run must not be re-invoked and doubled).
    cfg = Config(
        read_timeout=settings.agentcore_read_timeout,
        connect_timeout=10,
        retries={"max_attempts": 0, "mode": "standard"},
    )
    return boto3.client("bedrock-agentcore", region_name=settings.aws_region, config=cfg)


def invoke_runtime(payload: dict, correlation_id: str) -> dict:
    """Send a DecomposeRequest dict to the AgentCore Runtime and return the VentureGraph dict.

    Raises botocore ClientError on invoke failure (handled by the app's AWS error handler).
    """
    log.info(
        "delegating to agentcore runtime",
        extra={"correlation_id": correlation_id, "operation": "decompose",
               "detail": settings.agentcore_runtime_arn.rsplit("/", 1)[-1]},
    )
    resp = _client().invoke_agent_runtime(
        agentRuntimeArn=settings.agentcore_runtime_arn,
        qualifier=settings.agentcore_qualifier,
        contentType="application/json",
        accept="application/json",
        payload=json.dumps(payload).encode("utf-8"),
    )
    body = resp["response"].read()
    return json.loads(body)
