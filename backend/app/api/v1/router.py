"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import (
    assistant,
    auth,
    diagnose,
    gaps,
    graph,
    health,
    lab,
    onboarding,
    overview,
    passport,
    path,
    pdfs,
    research,
    revision,
    root_cause,
    settings,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(graph.router)
api_router.include_router(onboarding.router)
api_router.include_router(diagnose.router)
api_router.include_router(overview.router)
api_router.include_router(research.router)
api_router.include_router(root_cause.router)
api_router.include_router(gaps.router)
api_router.include_router(path.router)
api_router.include_router(revision.router)
api_router.include_router(lab.router)
api_router.include_router(passport.router)
api_router.include_router(pdfs.router)
api_router.include_router(assistant.router)
api_router.include_router(settings.router)
