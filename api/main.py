"""
FastAPI Backend for BraTS DICOM Viewer Integration

Provides REST API for:
- Listing available patients
- Converting NIfTI to DICOM (with caching)
- Uploading to Orthanc PACS
- Querying study metadata for OHIF
"""

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from dicom_converter import convert_patient_to_dicom
from orthanc_client import OrthancClient


# ==================== Configuration ====================

# Get absolute paths relative to this file
API_DIR = Path(__file__).parent.absolute()
PROJECT_ROOT = API_DIR.parent

CONFIG = {
    "data_dirs": [
        str(PROJECT_ROOT / "data" / "training_data1_v2"),
        str(PROJECT_ROOT / "data" / "training_data_additional"),
        str(PROJECT_ROOT / "data" / "validation_data"),
    ],
    "cache_dir": str(PROJECT_ROOT / "dicom_cache"),
    "orthanc_url": "http://localhost:8042",
    "model_checkpoint": str(PROJECT_ROOT / "code" / "checkpoints" / "base_run2" / "best_model.pth"),
}


# ==================== FastAPI App ====================

app = FastAPI(
    title="BraTS DICOM Bridge API",
    description="Convert BraTS NIfTI data to DICOM and serve to OHIF viewer",
    version="1.0.0"
)

# Enable CORS for OHIF integration and frontend (localhost:5173)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict to specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Volume-Shape", "X-Volume-Dtype", "X-Slice-Index", "X-Slice-Axis", "X-Total-Slices"],
)

# Mount static files (for patient selector UI)
app.mount("/static", StaticFiles(directory=str(API_DIR / "static")), name="static")

# Initialize Orthanc client
orthanc = OrthancClient(base_url=CONFIG["orthanc_url"])

# Mount new routers for custom viewer
from routers import volumes_router, metadata_router

app.include_router(volumes_router, prefix="/api")
app.include_router(metadata_router, prefix="/api")


# ==================== Request/Response Models ====================

class StudyRequest(BaseModel):
    """Request model for study conversion"""
    patient_id: str


class StudyResponse(BaseModel):
    """Response model for study conversion"""
    patient_id: str
    study_uid: str
    dicom_dir: str
    series_count: int
    has_segmentation: bool
    cached: bool
    orthanc_url: str


# ==================== Helper Functions ====================

def get_all_patient_ids() -> list[str]:
    """
    Scan data directories and return list of all patient IDs.

    Returns:
        List of patient IDs (e.g., ["BraTS-GLI-00005-100", ...])
    """
    patient_ids = []

    for data_dir in CONFIG["data_dirs"]:
        if not os.path.exists(data_dir):
            continue

        for entry in os.listdir(data_dir):
            patient_path = os.path.join(data_dir, entry)
            if os.path.isdir(patient_path) and entry.startswith("BraTS"):
                patient_ids.append(entry)

    return sorted(patient_ids)


def is_patient_cached(patient_id: str) -> bool:
    """
    Check if DICOM conversion already exists in cache.

    Args:
        patient_id: Patient identifier

    Returns:
        True if cached DICOMs exist, False otherwise
    """
    cache_path = os.path.join(CONFIG["cache_dir"], patient_id)
    if not os.path.exists(cache_path):
        return False

    # Check if directory has DICOM files
    dcm_files = [f for f in os.listdir(cache_path) if f.endswith('.dcm')]
    return len(dcm_files) > 0


def get_cached_study_info(patient_id: str) -> Optional[dict]:
    """
    Get study information from cached DICOM directory.

    Args:
        patient_id: Patient identifier

    Returns:
        Dictionary with study info, or None if not cached
    """
    if not is_patient_cached(patient_id):
        return None

    cache_path = os.path.join(CONFIG["cache_dir"], patient_id)

    # Import here to avoid loading pydicom at module level
    import pydicom

    # Read first DICOM file to get Study UID
    dcm_files = [f for f in os.listdir(cache_path) if f.endswith('.dcm')]
    if dcm_files:
        first_dcm = pydicom.dcmread(os.path.join(cache_path, dcm_files[0]))
        study_uid = first_dcm.StudyInstanceUID

        # Count series
        has_seg = os.path.exists(os.path.join(cache_path, "segmentation.dcm"))
        series_count = 4 + (1 if has_seg else 0)

        return {
            "patient_id": patient_id,
            "study_uid": study_uid,
            "dicom_dir": cache_path,
            "series_count": series_count,
            "has_segmentation": has_seg
        }

    return None


# ==================== API Endpoints ====================

@app.get("/")
async def root():
    """Root endpoint - redirect to patient selector UI"""
    return {
        "message": "BraTS DICOM Bridge API",
        "patient_selector": "/static/index.html",
        "docs": "/docs"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    orthanc_healthy = orthanc.health_check()

    return {
        "status": "healthy",
        "orthanc_connected": orthanc_healthy,
        "orthanc_url": CONFIG["orthanc_url"]
    }


@app.get("/api/patients")
async def list_patients():
    """
    Get list of all available patient IDs.

    Returns:
        List of patient identifiers
    """
    patient_ids = get_all_patient_ids()

    return {
        "count": len(patient_ids),
        "patients": patient_ids
    }


@app.post("/api/request-study", response_model=StudyResponse)
async def request_study(request: StudyRequest):
    """
    Request a study for OHIF viewing.

    If DICOM already exists in cache, return immediately.
    Otherwise, convert NIfTI to DICOM, upload to Orthanc, and cache.

    Args:
        request: StudyRequest with patient_id

    Returns:
        StudyResponse with study details
    """
    patient_id = request.patient_id

    # Check if already cached
    if is_patient_cached(patient_id):
        print(f"Study for {patient_id} found in cache")

        cached_info = get_cached_study_info(patient_id)
        if cached_info:
            # Check if already in Orthanc
            if not orthanc.study_exists(cached_info["study_uid"]):
                print(f"Uploading cached study to Orthanc...")
                orthanc.upload_dicom_directory(cached_info["dicom_dir"])

            return StudyResponse(
                **cached_info,
                cached=True,
                orthanc_url=CONFIG["orthanc_url"]
            )

    # Not cached - need to convert
    print(f"Converting {patient_id} from NIfTI to DICOM...")

    try:
        result = convert_patient_to_dicom(
            patient_id=patient_id,
            data_dirs=CONFIG["data_dirs"],
            output_cache_dir=CONFIG["cache_dir"]
        )

        # Upload to Orthanc
        print(f"Uploading to Orthanc...")
        upload_result = orthanc.upload_dicom_directory(result["dicom_dir"])

        if upload_result["errors"] > 0:
            print(f"Warning: {upload_result['errors']} files failed to upload")
            # Print first few error details
            if "error_details" in upload_result and upload_result["error_details"]:
                print(f"First error: {upload_result['error_details'][0]}")

        return StudyResponse(
            **result,
            cached=False,
            orthanc_url=CONFIG["orthanc_url"]
        )

    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        import traceback
        print(f"ERROR during conversion: {str(e)}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Conversion failed: {str(e)}")


@app.get("/api/studies/{patient_id}")
async def get_patient_studies(patient_id: str):
    """
    Get study metadata for a patient from Orthanc.

    Args:
        patient_id: Patient identifier

    Returns:
        Study metadata from Orthanc
    """
    studies = orthanc.get_studies_for_patient(patient_id)

    if not studies:
        raise HTTPException(
            status_code=404,
            detail=f"No studies found for patient {patient_id} in Orthanc"
        )

    return {
        "patient_id": patient_id,
        "studies": studies
    }


@app.get("/api/cache/status")
async def cache_status():
    """
    Get cache statistics.

    Returns:
        Dictionary with cache information
    """
    cache_dir = CONFIG["cache_dir"]

    if not os.path.exists(cache_dir):
        return {
            "cache_exists": False,
            "cached_patients": 0,
            "cache_dir": cache_dir
        }

    cached_patients = [
        d for d in os.listdir(cache_dir)
        if os.path.isdir(os.path.join(cache_dir, d))
    ]

    return {
        "cache_exists": True,
        "cached_patients": len(cached_patients),
        "cache_dir": cache_dir,
        "patients": cached_patients
    }


@app.delete("/api/cache/{patient_id}")
async def clear_patient_cache(patient_id: str):
    """
    Clear cached DICOM files for a patient (for testing).

    Args:
        patient_id: Patient identifier

    Returns:
        Status message
    """
    import shutil

    cache_path = os.path.join(CONFIG["cache_dir"], patient_id)

    if not os.path.exists(cache_path):
        raise HTTPException(
            status_code=404,
            detail=f"No cache found for patient {patient_id}"
        )

    try:
        shutil.rmtree(cache_path)
        return {
            "status": "success",
            "message": f"Cache cleared for {patient_id}"
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to clear cache: {str(e)}"
        )


# ==================== Startup Event ====================

@app.on_event("startup")
async def startup_event():
    """Run on application startup"""
    print("=" * 60)
    print("BraTS DICOM Bridge API - Starting")
    print("=" * 60)
    print(f"Data directories:")
    for data_dir in CONFIG["data_dirs"]:
        exists = "✓" if os.path.exists(data_dir) else "✗"
        print(f"  {exists} {data_dir}")

    print(f"\nCache directory: {CONFIG['cache_dir']}")
    print(f"Orthanc URL: {CONFIG['orthanc_url']}")

    # Initialize database for custom viewer
    from database import init_db, get_database_path

    try:
        await init_db()
        print(f"✓ Database initialized at: {get_database_path()}")
    except Exception as e:
        print(f"✗ Warning: Database initialization failed: {e}")

    # Check Orthanc connection
    if orthanc.health_check():
        print("✓ Orthanc connection successful")
    else:
        print("✗ Warning: Cannot connect to Orthanc")
        print("  Make sure Orthanc is running: cd pacs-bridge && docker-compose up")

    # Count available patients
    patients = get_all_patient_ids()
    print(f"\n✓ Found {len(patients)} patients")

    print("=" * 60)
    print("API ready at: http://localhost:8000")
    print("Patient selector: http://localhost:8000/static/index.html")
    print("API docs: http://localhost:8000/docs")
    print("\nNew Viewer Endpoints:")
    print("  GET  /api/studies - List studies")
    print("  POST /api/upload - Upload NIfTI files")
    print("  GET  /api/volumes/{id}/metadata - Volume metadata")
    print("  GET  /api/volumes/{id}/slice - Get slice (binary)")
    print("  GET  /api/volumes/{id}/data - Get full volume (binary)")
    print("=" * 60)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
