from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from sentinel_ai.core.config import get_settings

router = APIRouter(
    prefix="/health",
    tags=["Health"],
)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str


@router.get(
    "/live",
    response_model=HealthResponse,
)
async def liveness() -> HealthResponse:

    settings = get_settings()

    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
    )
