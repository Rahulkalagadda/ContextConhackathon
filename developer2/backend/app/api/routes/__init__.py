"""API route registrations for TrailGuard Developer 2."""

from app.api.routes.agents import router as agents_router
from app.api.routes.audits import router as audits_router
from app.api.routes.benchmarks import router as benchmarks_router
from app.api.routes.evaluations import router as evaluations_router
from app.api.routes.health import router as health_router
from app.api.routes.investigations import router as investigations_router
from app.api.routes.v1 import router as v1_router

__all__ = [
    "agents_router",
    "audits_router",
    "benchmarks_router",
    "evaluations_router",
    "health_router",
    "investigations_router",
    "v1_router",
]
