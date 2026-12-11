"""LIFESKILL AI FastAPI application entry point."""

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import Base, get_engine, get_session_factory
from app.core.logging import configure_logging
from app.seed.seed_data import seed_database

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger("lifeskill.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("Starting LIFESKILL AI backend", extra={"status_code": 0})
    if settings.environment.lower() == "production" and (
        "dev-only" in settings.jwt_secret_key or len(settings.jwt_secret_key) < 32
    ):
        raise RuntimeError(
            "Production environment requires a non-default JWT_SECRET_KEY >= 32 characters."
        )
    if settings.database_url.startswith("sqlite"):
        engine = get_engine()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = get_session_factory()
        async with factory() as session:
            await seed_database(session)
            await session.commit()
        logger.info("Initialized local SQLite dev database and curated seed graph")
    yield
    logger.info("Shutting down LIFESKILL AI backend", extra={"status_code": 0})


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Cross-Domain Personal Knowledge Intelligence System. "
            "Separates mastery probability, epistemic uncertainty, and fragile mastery risk."
        ),
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url=f"{settings.api_v1_prefix}/docs",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @application.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        request_id = str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "HTTP request processed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
            },
        )
        return response

    application.include_router(api_router, prefix=settings.api_v1_prefix)
    return application


app = create_app()
