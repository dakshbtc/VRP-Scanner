from fastapi import APIRouter
from . import health, api, vrp

# Create main router
router = APIRouter()

# Include sub-routers
router.include_router(health.router, tags=["health"])
router.include_router(api.router, prefix="/api/v1", tags=["api"])
router.include_router(vrp.router, prefix="/api/v1", tags=["vrp"])

__all__ = ["router"]

