"""
FastAPI Backend for BraTS DICOM Viewer Integration

Provides REST API for:
- Listing the cases available under data/ (patient picker)
- Converting NIfTI to DICOM (with caching)
- Uploading to Orthanc PACS
- Querying study metadata for OHIF

Research prototype for local use: there is no authentication, so the server binds to
localhost and only accepts browser requests from local origins.
"""

import os
import re
import shutil
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from dicom_converter import (
    convert_patient_to_dicom,
    is_conversion_current,
    seg_output_path,
)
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
    # Optional model predictions, one `<case id>_seg.nii.gz` per case, as written by
    # `python code/inference.py --output_dir predictions` (see also tools/demo.py).
    "prediction_dir": str(PROJECT_ROOT / "predictions" / "masks"),
    "orthanc_url": os.environ.get("ORTHANC_URL", "http://localhost:8042"),
}

# Case folders are named like "BraTS-GLI-00005-100". Identifiers arriving in requests
# are checked against this pattern before they are used in a filesystem path.
CASE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


# ==================== FastAPI App ====================

app = FastAPI(
    title="BraTS DICOM Bridge API",
    description="Convert BraTS NIfTI data to DICOM and serve to OHIF viewer",
    version="1.0.0"
)

# CORS: the React viewer (Vite dev server on :5173) calls this API from another port.
# Only local origins are allowed; nothing here is meant to be reachable from elsewhere.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Volume-Shape", "X-Volume-Dtype", "X-Slice-Index", "X-Slice-Axis", "X-Total-Slices",
                    "X-Slice-Orientation"],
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
    has_prediction: bool = False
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


def validate_case_id(patient_id: str) -> str:
    """
    Reject identifiers that are not plain case names.

    Request values end up in filesystem paths (data folder, DICOM cache), so anything
    containing a path separator or starting with a dot is refused.

    Raises:
        HTTPException: 400 if the identifier is not a plain case name.
    """
    if not CASE_ID_PATTERN.fullmatch(patient_id):
        raise HTTPException(status_code=400, detail="Invalid case identifier")
    return patient_id


def find_case_dir(patient_id: str) -> Optional[str]:
    """Return the data folder of a case, or None if it is not under any data directory."""
    for data_dir in CONFIG["data_dirs"]:
        path = os.path.join(data_dir, patient_id)
        if os.path.isdir(path):
            return path
    return None


def find_prediction(patient_id: str) -> Optional[str]:
    """Return the path of a local model prediction for the case, if one exists."""
    path = os.path.join(CONFIG["prediction_dir"], f"{patient_id}_seg.nii.gz")
    return path if os.path.isfile(path) else None


def is_patient_cached(patient_id: str) -> bool:
    """
    Check if an up-to-date DICOM conversion exists in cache.

    A cached conversion is reused only if it was written by the current converter
    version and it reflects the prediction currently on disk: the prediction SEG must
    exist exactly when a prediction file exists, and must not be older than it.

    Args:
        patient_id: Patient identifier

    Returns:
        True if the cached DICOMs can be served as they are, False otherwise
    """
    cache_path = os.path.join(CONFIG["cache_dir"], patient_id)
    if not os.path.isdir(cache_path) or not is_conversion_current(cache_path):
        return False

    prediction = find_prediction(patient_id)
    cached_prediction = seg_output_path(cache_path, "prediction")
    if (prediction is None) != (not os.path.exists(cached_prediction)):
        return False
    if prediction and os.path.getmtime(prediction) > os.path.getmtime(cached_prediction):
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
        first_dcm = pydicom.dcmread(
            os.path.join(cache_path, dcm_files[0]), stop_before_pixels=True
        )
        study_uid = first_dcm.StudyInstanceUID

        # Count series: 4 MR + one SEG per converted mask
        has_seg = os.path.exists(seg_output_path(cache_path, "ground_truth"))
        has_prediction = os.path.exists(seg_output_path(cache_path, "prediction"))
        series_count = 4 + int(has_seg) + int(has_prediction)

        return {
            "patient_id": patient_id,
            "study_uid": study_uid,
            "dicom_dir": cache_path,
            "series_count": series_count,
            "has_segmentation": has_seg,
            "has_prediction": has_prediction,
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


@app.get("/api/pacs/cases")
async def list_cases(split: Optional[str] = None):
    """
    List the cases found under the data directories, for the patient picker.

    Args:
        split: "training" for the labelled training folders, "validation" for the
            official validation folder (no labels), or omitted for every case.

    Returns:
        The case identifiers and, per case, whether a ground-truth mask and a local
        model prediction are available.
    """
    if split not in (None, "training", "validation"):
        raise HTTPException(status_code=400, detail="split must be training or validation")

    cases = []
    for patient_id in get_all_patient_ids():
        case_dir = find_case_dir(patient_id)
        in_validation = os.path.basename(os.path.dirname(case_dir)) == "validation_data"
        if split is not None and in_validation != (split == "validation"):
            continue
        cases.append({
            "id": patient_id,
            "has_ground_truth": os.path.exists(
                os.path.join(case_dir, f"{patient_id}-seg.nii.gz")
            ),
            "has_prediction": find_prediction(patient_id) is not None,
        })

    return {
        "count": len(cases),
        "cases": cases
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
    patient_id = validate_case_id(request.patient_id)
    if find_case_dir(patient_id) is None:
        raise HTTPException(status_code=404, detail=f"Case {patient_id} not found under data/")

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
            output_cache_dir=CONFIG["cache_dir"],
            prediction_path=find_prediction(patient_id),
        )

        # Orthanc keeps the first copy of an instance it already has, so a study left
        # from an earlier conversion is removed before the new one is uploaded.
        if orthanc.study_exists(result["study_uid"]):
            orthanc.delete_study(result["study_uid"])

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


@app.get("/api/pacs/studies/{patient_id}")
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
    validate_case_id(patient_id)
    cache_root = os.path.realpath(CONFIG["cache_dir"])
    cache_path = os.path.realpath(os.path.join(cache_root, patient_id))

    # Only a direct child of the cache directory may be removed.
    if os.path.dirname(cache_path) != cache_root:
        raise HTTPException(status_code=400, detail="Invalid case identifier")

    if not os.path.isdir(cache_path):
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
        exists = "found  " if os.path.exists(data_dir) else "missing"
        print(f"  {exists} {data_dir}")

    print(f"\nCache directory: {CONFIG['cache_dir']}")
    print(f"Prediction directory: {CONFIG['prediction_dir']}")
    print(f"Orthanc URL: {CONFIG['orthanc_url']}")

    # Initialize database for custom viewer
    from database import init_db, get_database_path

    try:
        await init_db()
        print(f"Database initialized at: {get_database_path()}")
    except Exception as e:
        print(f"Warning: Database initialization failed: {e}")

    # Check Orthanc connection
    if orthanc.health_check():
        print("Orthanc connection successful")
    else:
        print("Warning: Cannot connect to Orthanc")
        print("  Make sure Orthanc is running: cd pacs-bridge && docker-compose up")

    # Count available patients
    patients = get_all_patient_ids()
    print(f"\nFound {len(patients)} patients")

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
    uvicorn.run(app, host="127.0.0.1", port=8000)
