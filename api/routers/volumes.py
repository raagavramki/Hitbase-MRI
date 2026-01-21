"""
Volume data router for the MRI Viewer API.

Provides endpoints for:
- GET /volumes/{id}/metadata: Volume metadata (JSON)
- GET /volumes/{id}/slice: Single 2D slice (raw binary)
- GET /volumes/{id}/data: Full volume (raw binary stream)

Per VIEWER_ARCHITECTURE.md:
- Binary responses use application/octet-stream (Anti-Pattern 2)
- Headers include X-Volume-Shape and X-Volume-Dtype
- Uses StreamingResponse for large data transfers

Usage:
    from routers.volumes import router
    app.include_router(router, prefix="/api")
"""

import io
from typing import Optional

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from database import get_db
from services.metadata import MetadataService
from services.volume_service import VolumeService
from models.schemas import VolumeMetadataResponse, SegmentationColormapResponse


router = APIRouter(tags=["volumes"])

# Singleton volume service (stateless)
_volume_service = VolumeService()


def get_volume_service() -> VolumeService:
    """Dependency injection for VolumeService."""
    return _volume_service


# ==================== Volume Metadata Endpoint ====================

@router.get(
    "/volumes/{volume_id}/metadata",
    response_model=VolumeMetadataResponse,
    summary="Get volume metadata",
    description="Returns JSON metadata for a volume including shape, spacing, origin, and windowing defaults.",
)
async def get_volume_metadata(
    volume_id: str,
    db: AsyncSession = Depends(get_db),
) -> VolumeMetadataResponse:
    """
    Get volume metadata in JSON format.

    Per VIEWER_ARCHITECTURE.md API contract for GET /api/volumes/{volume_id}/metadata.

    Args:
        volume_id: Unique volume identifier.
        db: Database session (injected).

    Returns:
        VolumeMetadataResponse with shape, spacing, origin, windowing, etc.

    Raises:
        HTTPException 404: Volume not found.
    """
    service = MetadataService(db)
    metadata = await service.get_volume_metadata(volume_id)

    if not metadata:
        raise HTTPException(status_code=404, detail=f"Volume {volume_id} not found")

    return metadata


# ==================== Slice Endpoint ====================

@router.get(
    "/volumes/{volume_id}/slice",
    summary="Get single 2D slice",
    description="Returns a single 2D slice as raw binary data (float32).",
    responses={
        200: {
            "content": {"application/octet-stream": {}},
            "description": "Raw binary slice data",
            "headers": {
                "X-Volume-Shape": {"description": "Slice dimensions as 'width,height'"},
                "X-Volume-Dtype": {"description": "NumPy dtype (float32)"},
                "X-Slice-Index": {"description": "Slice index returned"},
                "X-Slice-Axis": {"description": "Axis name (axial/coronal/sagittal)"},
            },
        },
    },
)
async def get_volume_slice(
    volume_id: str,
    index: int = Query(..., ge=0, description="Slice index (0-based)"),
    axis: int = Query(2, ge=0, le=2, description="Axis: 0=sagittal, 1=coronal, 2=axial"),
    db: AsyncSession = Depends(get_db),
    volume_service: VolumeService = Depends(get_volume_service),
) -> StreamingResponse:
    """
    Get a single 2D slice from a volume as raw binary.

    Per VIEWER_ARCHITECTURE.md:
    - Returns raw binary (not base64/PNG) for performance
    - Frontend receives ArrayBuffer directly

    Args:
        volume_id: Unique volume identifier.
        index: Slice index (0-based).
        axis: Axis perpendicular to slice (0=sagittal, 1=coronal, 2=axial).
        db: Database session (injected).
        volume_service: Volume service (injected).

    Returns:
        StreamingResponse with raw float32 binary data.

    Raises:
        HTTPException 404: Volume not found.
        HTTPException 400: Invalid slice index.
    """
    # Get volume from database to find file path
    metadata_service = MetadataService(db)
    volume = await metadata_service.get_volume(volume_id)

    if not volume:
        raise HTTPException(status_code=404, detail=f"Volume {volume_id} not found")

    # Read slice from file
    try:
        slice_data, slice_meta = volume_service.read_slice_with_metadata(
            volume.file_path, index, axis
        )
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"Volume file not found: {volume.file_path}"
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Convert to bytes
    slice_bytes = slice_data.astype(np.float32).tobytes()

    # Build response with metadata headers
    headers = {
        "X-Volume-Shape": f"{slice_data.shape[0]},{slice_data.shape[1]}",
        "X-Volume-Dtype": "float32",
        "X-Slice-Index": str(index),
        "X-Slice-Axis": slice_meta["axis_name"],
        "X-Total-Slices": str(slice_meta["total_slices"]),
        "Content-Length": str(len(slice_bytes)),
    }

    return StreamingResponse(
        io.BytesIO(slice_bytes),
        media_type="application/octet-stream",
        headers=headers,
    )


# ==================== Full Volume Data Endpoint ====================

@router.get(
    "/volumes/{volume_id}/data",
    summary="Get full volume data",
    description="Streams the entire 3D volume as raw binary data (float32).",
    responses={
        200: {
            "content": {"application/octet-stream": {}},
            "description": "Raw binary volume data",
            "headers": {
                "X-Volume-Shape": {"description": "Volume dimensions as 'x,y,z'"},
                "X-Volume-Dtype": {"description": "NumPy dtype (float32)"},
            },
        },
    },
)
async def get_volume_data(
    volume_id: str,
    dtype: str = Query("float32", description="Output dtype (float32 or uint16)"),
    db: AsyncSession = Depends(get_db),
    volume_service: VolumeService = Depends(get_volume_service),
) -> StreamingResponse:
    """
    Stream the full 3D volume as raw binary data.

    Per VIEWER_ARCHITECTURE.md API contract for GET /api/volumes/{volume_id}/data.

    WARNING: This loads the entire volume into memory. For large volumes,
    consider using the slice endpoint for lazy loading.

    Args:
        volume_id: Unique volume identifier.
        dtype: Output data type (float32 or uint16).
        db: Database session (injected).
        volume_service: Volume service (injected).

    Returns:
        StreamingResponse with raw binary volume data.

    Raises:
        HTTPException 404: Volume not found.
        HTTPException 400: Invalid dtype.
    """
    # Validate dtype
    if dtype not in ("float32", "uint16"):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dtype: {dtype}. Must be 'float32' or 'uint16'."
        )

    # Get volume from database
    metadata_service = MetadataService(db)
    volume = await metadata_service.get_volume(volume_id)

    if not volume:
        raise HTTPException(status_code=404, detail=f"Volume {volume_id} not found")

    # Load full volume
    try:
        data = volume_service.load_volume_data(volume.file_path)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"Volume file not found: {volume.file_path}"
        )
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))

    # Convert to requested dtype
    if dtype == "float32":
        data_typed = data.astype(np.float32)
    else:  # uint16
        # Normalize to 0-65535 range
        data_min = data.min()
        data_max = data.max()
        if data_max > data_min:
            data_normalized = (data - data_min) / (data_max - data_min) * 65535
        else:
            data_normalized = data - data_min
        data_typed = data_normalized.astype(np.uint16)

    # Convert to bytes
    volume_bytes = data_typed.tobytes()

    # Build response headers
    shape = data.shape
    headers = {
        "X-Volume-Shape": f"{shape[0]},{shape[1]},{shape[2]}",
        "X-Volume-Dtype": dtype,
        "Content-Length": str(len(volume_bytes)),
    }

    # Use generator for streaming large data
    def generate_chunks():
        """Yield volume data in chunks for streaming."""
        chunk_size = 1024 * 1024  # 1MB chunks
        buffer = io.BytesIO(volume_bytes)
        while True:
            chunk = buffer.read(chunk_size)
            if not chunk:
                break
            yield chunk

    return StreamingResponse(
        generate_chunks(),
        media_type="application/octet-stream",
        headers=headers,
    )


# ==================== Segmentation Colormap Endpoint ====================

@router.get(
    "/segmentations/{seg_id}/colormap",
    response_model=SegmentationColormapResponse,
    summary="Get segmentation colormap",
    description="Returns the colormap (label values, names, colors) for a segmentation volume.",
)
async def get_segmentation_colormap(
    seg_id: str,
    db: AsyncSession = Depends(get_db),
) -> SegmentationColormapResponse:
    """
    Get colormap for a segmentation volume.

    Per VIEWER_ARCHITECTURE.md API contract for GET /api/segmentations/{seg_id}/colormap.

    Args:
        seg_id: Segmentation volume ID.
        db: Database session (injected).

    Returns:
        SegmentationColormapResponse with segment labels, colors, and opacities.

    Raises:
        HTTPException 404: Segmentation not found.
    """
    service = MetadataService(db)
    colormap = await service.get_segmentation_colormap(seg_id)

    if not colormap:
        raise HTTPException(
            status_code=404,
            detail=f"Segmentation {seg_id} not found or has no labels"
        )

    return colormap


# ==================== Volume Shape Endpoint (Quick Check) ====================

@router.get(
    "/volumes/{volume_id}/shape",
    summary="Get volume shape",
    description="Quick endpoint to get volume dimensions without loading data.",
)
async def get_volume_shape(
    volume_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Get volume shape without loading data.

    Useful for checking dimensions before requesting full volume.

    Args:
        volume_id: Unique volume identifier.
        db: Database session (injected).

    Returns:
        Dictionary with shape array and total voxels.
    """
    metadata_service = MetadataService(db)
    volume = await metadata_service.get_volume(volume_id)

    if not volume:
        raise HTTPException(status_code=404, detail=f"Volume {volume_id} not found")

    return {
        "volume_id": volume_id,
        "shape": [volume.shape_x, volume.shape_y, volume.shape_z],
        "total_voxels": volume.shape_x * volume.shape_y * volume.shape_z,
        "estimated_size_mb": (
            volume.shape_x * volume.shape_y * volume.shape_z * 4 / (1024 * 1024)
        ),  # float32 = 4 bytes
    }
