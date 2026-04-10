from fastapi import APIRouter

from app.api.endpoints import (
    candidates,
    companies,
    founder_enrichment,
    ingest,
    internal,
    stats,
)


api_router = APIRouter()
api_router.include_router(stats.router, tags=["stats"])
api_router.include_router(ingest.router, prefix="/import", tags=["import"])
api_router.include_router(ingest.router, prefix="/crawler", tags=["crawler-compat"])
api_router.include_router(internal.router, prefix="/internal", tags=["internal"])
api_router.include_router(
    founder_enrichment.router,
    prefix="/internal/founders/enrich",
    tags=["founder-enrichment"],
)
api_router.include_router(companies.router, prefix="/companies", tags=["companies"])
api_router.include_router(candidates.router, prefix="/candidates", tags=["candidates"])
