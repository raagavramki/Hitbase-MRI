"""
Routers package for the MRI Viewer API.

Contains FastAPI routers:
- volumes.py: Volume data endpoints (metadata, slices, binary data)
- metadata.py: Study/series metadata and upload endpoints

Usage:
    from routers import volumes_router, metadata_router

    app.include_router(volumes_router, prefix="/api")
    app.include_router(metadata_router, prefix="/api")
"""

from routers.volumes import router as volumes_router
from routers.metadata import router as metadata_router

__all__ = ["volumes_router", "metadata_router"]
