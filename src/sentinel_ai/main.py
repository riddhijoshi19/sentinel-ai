from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from sentinel_ai.api.auth import router as auth_router
from sentinel_ai.api.health import router as health_router
from sentinel_ai.api.incidents import router as incidents_router
from sentinel_ai.core.config import get_settings
from sentinel_ai.core.logging import configure_logging

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):

    settings = get_settings()

    if settings.environment == "production" and (
        settings.operator_password_hash is None
        or not settings.operator_password_hash.get_secret_value().startswith(
            "$argon2id$"
        )
        or len(settings.jwt_secret_key.get_secret_value()) < 32
        or settings.jwt_secret_key.get_secret_value()
        == "dev-insecure-secret-change-in-prod"
    ):
        raise RuntimeError(
            "Production requires an operator password hash and a strong JWT signing secret."
        )
    configure_logging(settings.log_level)

    logger.info(
        "application_started",
        service=settings.app_name,
        environment=settings.environment,
        version=settings.app_version,
    )

    try:
        yield

    finally:
        logger.info("application_stopped")


def create_app() -> FastAPI:

    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=("Agentic software incident investigation platform."),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    application.include_router(auth_router)
    application.include_router(health_router)
    application.include_router(incidents_router)

    return application


app = create_app()
