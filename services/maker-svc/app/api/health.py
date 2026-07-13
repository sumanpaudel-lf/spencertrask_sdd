from fastapi import APIRouter

from ..agents import knowledge
from ..config import settings

router = APIRouter(tags=["health"])


@router.get("/api/v1/health")
async def health() -> dict:
    briefs = knowledge.load_briefs()
    return {
        "status": "ok",
        "service": settings.service_name,
        "region": settings.aws_region,
        "models": {
            "major": settings.major_model,
            "worker": settings.worker_model,
            "validator": settings.validator_model,
        },
        "knowledge_loaded": [label for label, _ in briefs],
    }
