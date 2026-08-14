"""API routers."""

from fastapi import APIRouter

from api.routes import (
    agents,
    alerts,
    audit,
    auth,
    automation,
    checks,
    dashboard,
    health,
    servers,
    users,
)

#: Routers mounted under the versioned API prefix.
api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(servers.router)
api_router.include_router(checks.router)
api_router.include_router(alerts.router)
api_router.include_router(automation.router)
api_router.include_router(agents.router)
api_router.include_router(audit.router)
api_router.include_router(dashboard.router)

__all__ = ["api_router", "health"]
