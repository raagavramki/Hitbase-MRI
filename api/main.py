"""
FastAPI Backend for BraTS DICOM Viewer Integration

Provides REST API for:
- Listing available patients (from GCS or Local Fallback)
- Converting NIfTI to DICOM (with caching)
- Uploading to Orthanc PACS
- Querying study metadata for OHIF
"""

import os
import shutil
from pathlib import Path
from typing import Optional, List

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Internal modules
from dicom_converter import convert_patient_to_dicom
from orthanc_client import OrthancClient
from gcs_data_handler import GCSDataHandler

# ==================== Configuration ====================

API_DIR = Path(__file__).parent.absolute()
PROJECT_ROOT = API_DIR.parent

# 1. DATA DIRECTORIES (Local Fallback)
# Used only if GCS is unavailable or fails.
DATA_DIRS_ENV = os.environ.get("DATA_DIRS")
if DATA_DIRS_ENV:
    local_data_dirs = [p for p in DATA_DIRS_ENV.split(":") if p]
else:
    local_data_dirs = [
        str(PROJECT_ROOT / "data" / "training_data1_v2"),
        str(PROJECT_ROOT / "data" / "training_data_additional"),
        str(PROJECT_ROOT / "data" / "validation_data"),
    ]

CONFIG = {
    # Local fallback directories
    "local_data_dirs": local_data_dirs,
    
    # GCS Configuration
    "gcs_bucket": os.getenv("BRATS_BUCKET", "brats-data"),
    "train_prefix": os.getenv("BRATS_TRAIN_PREFIX", "training/"),
    "val_prefix": os.getenv("BRATS_VAL_PREFIX", "validation/"),
    "val_masks_prefix": os.getenv("BRATS_VAL_MASKS_PREFIX", "inference_masks/masks/"),
    
    # Cache Locations (Cloud Run uses /tmp)
    "dicom_cache_dir": os.environ.get("DICOM_CACHE_DIR", "/tmp/dicom_cache"),
    "gcs_cache_dir": os.environ.get("GCS_CACHE_DIR", "/tmp/brats_gcs_cache"),
    
    # Orthanc URLs
    # 1. Internal: Used by Python to upload DICOMs (e.g., http://orthanc:8042)
    "orthanc_internal_url": os.environ.get("ORTHANC_INTERNAL_URL", "http://localhost:8042"),
    # 2. Public: Used by the Browser/OHIF to view images (e.g., https://my-app.run.app)
    "orthanc_public_url": os.environ.get("ORTHANC_URL", "http://localhost:8042"),
    
    "orthanc_user": os.getenv("ORTHANC_USER"),
    "orthanc_pass": os.getenv("ORTHANC_PASS"),
}

# ==================== Service Initialization ====================

# 1. Initialize GCS handler (safe, lazy-friendly)
try:
    gcs_handler = GCSDataHandler(
        bucket_name=CONFIG["gcs_bucket"],
        train_prefix=CONFIG["train_prefix"],
        val_prefix=CONFIG["val_prefix"],
        val_masks_prefix=CONFIG["val_masks_prefix"],
        cache_dir=CONFIG["gcs_cache_dir"],
    )
    print("[startup] GCSDataHandler initialised")
except Exception as e:
    # Do not crash container if GCS is misconfigured; fail lazily when endpoints are called.
    print(f"[startup] Failed to initialise GCSDataHandler: {e}")
    gcs_handler = None

# 2. Initialize Orthanc Client (Uses Internal URL)
try:
    orthanc = OrthancClient(
        base_url=CONFIG["orthanc_internal_url"],
        username=CONFIG["orthanc_user"],
        password=CONFIG["orthanc_pass"]
    )
    print("[startup] Orthanc client initialised")
except Exception as e:
    # Critical in production, but don't prevent the API from starting.
    print(f"[startup] Failed to initialise Orthanc client: {e}")
    orthanc = None

# ==================== FastAPI App ====================

app = FastAPI(
    title="BraTS DICOM Bridge API",
    description="Convert BraTS NIfTI data to DICOM and serve to OHIF viewer",
    version="2.0.0"
)

# Enable CORS for OHIF integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files (for patient selector UI)
static_dir = API_DIR / "static"
if not static_dir.exists():
    static_dir.mkdir(parents=True, exist_ok=True)

app.mount("/static", StaticFiles(directory=static_dir), name="static")

# ==================== Models ====================

class StudyRequest(BaseModel):
    """Request body for triggering a conversion"""
    patient_id: str
    split: str = "train"  # "train" or "val"

class StudyResponse(BaseModel):
    """Response sent to frontend"""
    patient_id: str
    study_uid: str
    dicom_dir: str
    series_count: int
    has_segmentation: bool
    cached: bool
    orthanc_url: str  # The PUBLIC URL for the browser

class CacheStatus(BaseModel):
    gcs_cache_exists: bool
    dicom_cache_exists: bool
    cached_patients_dicom: int

# ==================== Helper Functions ====================

def normalize_split(split: str) -> str:
    """Normalize 'train' -> 'training', 'val' -> 'validation'"""
    s = split.lower()
    if s in ["val", "valid", "validation"]:
        return "validation"
    return "training"

def get_all_patient_ids(dataset: str = "training") -> list[str]:
    """
    Get all patient IDs. 
    Priority: 1. GCS Bucket, 2. Local Disk (Fallback)
    """
    # 1. Try GCS
    try:
        patients = gcs_handler.list_patients(dataset=dataset)
        if patients:
            return patients
    except Exception as e:
        print(f"[WARN] Failed to list patients from GCS: {e}")

    # 2. Fallback: Local Scan
    print("[INFO] Falling back to local disk scan.")
    patient_ids = set()
    for data_dir in CONFIG["local_data_dirs"]:
        if not os.path.exists(data_dir):
            continue
        for entry in os.listdir(data_dir):
            if entry.startswith("BraTS") and os.path.isdir(os.path.join(data_dir, entry)):
                patient_ids.add(entry)
    return sorted(list(patient_ids))

def get_cached_dicom_info(patient_id: str) -> Optional[dict]:
    """Check if we have already converted this patient to DICOM in /tmp."""
    cache_path = Path(CONFIG["dicom_cache_dir"]) / patient_id
    
    if not cache_path.exists():
        return None

    # Check for DICOM files
    dcm_files = list(cache_path.glob("*.dcm"))
    if not dcm_files:
        return None

    try:
        # Import inside function to improve startup time
        import pydicom
        # Read first file for StudyUID
        ds = pydicom.dcmread(dcm_files[0], stop_before_pixels=True)
        study_uid = ds.StudyInstanceUID
        
        has_seg = (cache_path / "segmentation.dcm").exists()
        series_count = 4 + (1 if has_seg else 0)

        return {
            "patient_id": patient_id,
            "study_uid": study_uid,
            "dicom_dir": str(cache_path),
            "series_count": series_count,
            "has_segmentation": has_seg
        }
    except Exception as e:
        print(f"Error reading cached DICOM for {patient_id}: {e}")
        return None

# ==================== API Endpoints ====================

@app.get("/")
async def root():
    return {
        "message": "BraTS DICOM Bridge API (GCS Enabled)",
        "patient_selector": "/static/index.html",
        "docs": "/docs"
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        # "gcs_connected": gcs_handler is not None,
        "gcs_connected": bool(getattr(gcs_handler, "client", None)),
        "orthanc_url": CONFIG["orthanc_public_url"]
    }

@app.get("/api/patients")
async def list_patients(split: str = "train"):
    dataset = normalize_split(split)
    patient_ids = get_all_patient_ids(dataset=dataset)
    return {
        "count": len(patient_ids),
        "split": split,
        "patients": patient_ids
    }

@app.post("/api/request-study", response_model=StudyResponse)
async def request_study(request: StudyRequest):
    if orthanc is None:
        raise HTTPException(status_code=503, detail="Orthanc is not available (initialization failed)")

    if gcs_handler is None:
        raise HTTPException(status_code=503, detail="GCS handler is not available (initialization failed)")

    patient_id = request.patient_id.strip()
    split = normalize_split(request.split)

    # --- Step 1: Check DICOM Cache ---
    cached_info = get_cached_dicom_info(patient_id)
    if cached_info:
        print(f"DEBUG: Found cached DICOM for {patient_id}")
        
        # Verify it exists in Orthanc (in case Orthanc restarted)
        if not orthanc.study_exists(cached_info["study_uid"]):
            print(f"DEBUG: Re-uploading cached files to Orthanc...")
            orthanc.upload_dicom_directory(cached_info["dicom_dir"])

        return StudyResponse(
            **cached_info,
            cached=True,
            orthanc_url=CONFIG["orthanc_public_url"]
        )

    # --- Step 2: Download NIfTI from GCS ---
    print(f"DEBUG: No cache. Downloading {patient_id} from GCS ({split})...")
    local_patient_dir = None
    
    try:
        local_patient_dir, has_seg = gcs_handler.download_patient(
            patient_id=patient_id,
            dataset=split
        )
        # If Validation, try to get separate mask
        if split == "validation":
            seg_local_path = gcs_handler.get_segmentation_path(patient_id, dataset=split)
            if seg_local_path and local_patient_dir:
                dest = local_patient_dir / f"{patient_id})-seg.nii.gz"
                if not dest.exists():
                    shutil.copy(seg_local_path, dest)
    except Exception as e:
        print(f"ERROR: GCS Download failed: {e}")
        # Only error out if we have no local fallback data
        if not CONFIG["local_data_dirs"]:
             raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")

    # --- Step 3: Convert to DICOM ---
    # Determine source directory. 
    # If downloaded from GCS, we pass the PARENT of the patient folder.
    if local_patient_dir:
        conversion_source = [str(local_patient_dir.parent)]
    else:
        conversion_source = CONFIG["local_data_dirs"]

    print(f"DEBUG: Converting {patient_id}...")
    try:
        result = convert_patient_to_dicom(
            patient_id=patient_id,
            data_dirs=conversion_source,
            output_cache_dir=CONFIG["dicom_cache_dir"]
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Conversion failed: {str(e)}")

    # --- Step 4: Upload to Orthanc ---
    print(f"DEBUG: Uploading to Orthanc...")
    orthanc.upload_dicom_directory(result["dicom_dir"])

    return StudyResponse(
        **result,
        cached=False,
        orthanc_url=CONFIG["orthanc_public_url"]
    )

@app.get("/api/cache/status", response_model=CacheStatus)
async def cache_status():
    dicom_cache = Path(CONFIG["dicom_cache_dir"])
    dicom_count = 0
    if dicom_cache.exists():
        dicom_count = len([x for x in dicom_cache.iterdir() if x.is_dir()])
    
    return CacheStatus(
        gcs_cache_exists=Path(CONFIG["gcs_cache_dir"]).exists(),
        dicom_cache_exists=dicom_cache.exists(),
        cached_patients_dicom=dicom_count
    )

@app.delete("/api/cache/{patient_id}")
async def clear_patient_cache(patient_id: str):
    cache_path = Path(CONFIG["dicom_cache_dir"]) / patient_id
    if cache_path.exists():
        shutil.rmtree(cache_path)
        return {"status": "success", "message": f"Cleared {patient_id}"}
    raise HTTPException(status_code=404, detail="Cache not found")

# ==================== Startup Event ====================

@app.on_event("startup")
async def startup_event():
    """Run on application startup"""
    print("=" * 60)
    print("BraTS DICOM Bridge API (GCS Enabled) - Starting")
    print("=" * 60)
    
    # 1. Check GCS
    if gcs_handler.client:
        print(f"✓ GCS Connected: {CONFIG['gcs_bucket']}")
    else:
        print("✗ GCS Not Available (Using local fallback)")

    # 2. Check Directories
    print(f"DICOM Cache: {CONFIG['dicom_cache_dir']}")
    
    # 3. Check Orthanc
    print(f"Orthanc Internal: {CONFIG['orthanc_internal_url']}")
    print(f"Orthanc Public:   {CONFIG['orthanc_public_url']}")
    
    if orthanc.health_check():
        print("✓ Orthanc connection successful")
    else:
        print("✗ Warning: Cannot connect to Orthanc (Internal)")

    print("=" * 60)
    print("API ready at: http://localhost:8000")
    print("Patient selector: http://localhost:8000/static/index.html")
    print("=" * 60)

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)