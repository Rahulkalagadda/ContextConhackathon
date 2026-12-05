"""Route modules for health and versioned API endpoints."""

from app.api.routes.health import router as health_router
from app.api.routes.intelligence import router as intelligence_router
from app.api.routes.v1 import router as v1_router

__all__ = ["health_router", "intelligence_router", "v1_router"]
