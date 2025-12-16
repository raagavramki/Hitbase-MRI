"""
FastAPI Backend for BraTS DICOM Viewer Integration

Provides REST API for:
- Listing available patients (from GCS or Local Fallback)
- Converting NIfTI to DICOM (with caching)
- Uploading to Orthanc PACS
- Querying study metadata for OHIF
- Serving React SPA frontend
"""

import os
import shutil
from pathlib import Path
from typing import Optional, List

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Internal modules
from dicom_converter import convert_patient_to_dicom
from orthanc_client import OrthancClient
from gcs_data_handler import GCSDataHandler

# ==================== Configuration ====================

API_DIR = Path(__file__).parent
CONFIG = {
    # Data source configuration
    "local_data_dirs": [
        "Hitbase-MRI/data/training_data1_v2",
        "Hitbase-MRI/data/training_data_additional", 
        "Hitbase-MRI/data/validation_data"
    ],
    "dicom_cache_dir": "Hitbase-MRI/dicom_cache",
    
    # Orthanc configuration
    "orthanc_internal_url": os.getenv("ORTHANC_INTERNAL_URL", "http://localhost:8042"),
    "orthanc_url": os.getenv("ORTHANC_URL", "http://localhost:8042"),
    "orthanc_user": os.getenv("ORTHANC_USER", ""),
    "orthanc_pass": os.getenv("ORTHANC_PASS", ""),
    
    # GCS configuration (optional)
    "gcs_bucket": os.getenv("BRATS_BUCKET"),
    "gcs_train_prefix": os.getenv("BRATS_TRAIN_PREFIX", "training/"),
    "gcs_val_prefix": os.getenv("BRATS_VAL_PREFIX", "validation/"),
    "gcs_cache_dir": os.getenv("GCS_CACHE_DIR", "/tmp/gcs_cache"),
}

# Override with environment variables if provided
if os.getenv("DATA_DIRS"):
    CONFIG["local_data_dirs"] = os.getenv("DATA_DIRS").split(":")
if os.getenv("DICOM_CACHE_DIR"):
    CONFIG["dicom_cache_dir"] = os.getenv("DICOM_CACHE_DIR")

print(f"[startup] Configuration: {CONFIG}")

# 1. Initialize GCS Handler (if bucket configured)
gcs_handler = None
if CONFIG["gcs_bucket"]:
    try:
        gcs_handler = GCSDataHandler(
            bucket_name=CONFIG["gcs_bucket"],
            train_prefix=CONFIG["gcs_train_prefix"],
            val_prefix=CONFIG["gcs_val_prefix"],
            cache_dir=CONFIG["gcs_cache_dir"]
        )
        print(f"[startup] GCS handler initialized for bucket: {CONFIG['gcs_bucket']}")
    except Exception as e:
        print(f"[startup] Failed to initialize GCS handler: {e}")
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

# Mount static files for React app
static_dir = API_DIR / "static"
if not static_dir.exists():
    static_dir.mkdir(parents=True, exist_ok=True)

# Mount assets directory for Vite build (JS/CSS bundles)
assets_dir = static_dir / "assets"
if assets_dir.exists():
    app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

app.mount("/static", StaticFiles(directory=static_dir), name="static")

# ==================== Models ====================

class StudyRequest(BaseModel):
    """Request body for triggering a conversion"""
    patient_id: str
    split: str = "train"  # "train" or "val"

class StudyResponse(BaseModel):
    """Response sent to frontend"""
    success: bool
    message: str
    patient_id: str
    study_instance_uid: Optional[str] = None
    ohif_url: Optional[str] = None
    cache_status: Optional[dict] = None

class CacheStatus(BaseModel):
    patient_id: str
    cached: bool
    cache_path: Optional[str] = None
    dicom_files: Optional[List[str]] = None
    created_at: Optional[str] = None

class HealthStatus(BaseModel):
    status: str
    orthanc_connected: bool
    gcs_available: Optional[bool] = None
    cache_dir: str
    timestamp: str

# ==================== React SPA Routes ====================

@app.get("/")
async def serve_react_app():
    """Serve React SPA"""
    index_path = API_DIR / "static" / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    # Fallback to original HTML if React build doesn't exist
    fallback_path = API_DIR / "static" / "fallback" / "index.html"
    if fallback_path.exists():
        return FileResponse(fallback_path)
    return {"error": "Frontend not built"}

# ==================== API Routes ====================

@app.get("/api/patients")
async def list_patients(split: str = "training") -> List[str]:
    """List all available patients for the given split"""
    try:
        # Try GCS first if available
        if gcs_handler:
            try:
                patients = gcs_handler.list_patients(split)
                if patients:
                    print(f"[api] Found {len(patients)} patients in GCS ({split})")
                    return patients
            except Exception as e:
                print(f"[api] GCS fallback failed: {e}")
        
        # Fallback to local directories
        patients = []
        for data_dir in CONFIG["local_data_dirs"]:
            data_path = Path(data_dir)
            if data_path.exists():
                for patient_dir in data_path.iterdir():
                    if patient_dir.is_dir() and patient_dir.name.startswith("BraTS"):
                        patients.append(patient_dir.name)
        
        patients = sorted(list(set(patients)))
        print(f"[api] Found {len(patients)} patients locally ({split})")
        return patients
        
    except Exception as e:
        print(f"[api] Error listing patients: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to list patients: {str(e)}")

@app.post("/api/request-study")
async def request_study(request: StudyRequest) -> StudyResponse:
    """Convert patient data to DICOM and upload to Orthanc"""
    patient_id = request.patient_id
    split = request.split
    
    print(f"[api] Processing study request: {patient_id} ({split})")
    
    # --- Step 1: Check if already in Orthanc ---
    if orthanc:
        try:
            existing_study = orthanc.find_study_by_patient_id(patient_id)
            if existing_study:
                study_uid = existing_study.get("MainDicomTags", {}).get("StudyInstanceUID")
                ohif_url = f"{CONFIG['orthanc_url']}/ohif/viewer?StudyInstanceUIDs={study_uid}"
                
                return StudyResponse(
                    success=True,
                    message="Study already exists in Orthanc",
                    patient_id=patient_id,
                    study_instance_uid=study_uid,
                    ohif_url=ohif_url
                )
        except Exception as e:
            print(f"[api] Error checking existing study: {e}")
    
    # --- Step 2: Download from GCS if needed ---
    local_patient_dir = None
    if gcs_handler:
        try:
            local_patient_dir = gcs_handler.download_patient(patient_id, split)
            print(f"[api] Downloaded {patient_id} from GCS to {local_patient_dir}")
        except Exception as e:
            print(f"[api] GCS download failed, trying local: {e}")
    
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
    if not orthanc:
        raise HTTPException(status_code=503, detail="Orthanc client not available")
    
    try:
        upload_result = orthanc.upload_dicom_directory(result["dicom_dir"])
        study_uid = upload_result.get("study_instance_uid")
        
        if not study_uid:
            raise HTTPException(status_code=500, detail="Failed to get StudyInstanceUID from upload")
        
        # --- Step 5: Generate OHIF URL ---
        ohif_url = f"{CONFIG['orthanc_url']}/ohif/viewer?StudyInstanceUIDs={study_uid}"
        
        return StudyResponse(
            success=True,
            message="Study converted and uploaded successfully",
            patient_id=patient_id,
            study_instance_uid=study_uid,
            ohif_url=ohif_url,
            cache_status={
                "cached": True,
                "cache_path": result["dicom_dir"],
                "dicom_files": result.get("dicom_files", [])
            }
        )
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Upload to Orthanc failed: {str(e)}")

@app.get("/api/cache/{patient_id}")
async def get_cache_status(patient_id: str) -> CacheStatus:
    """Check if patient data is cached locally"""
    cache_dir = Path(CONFIG["dicom_cache_dir"]) / patient_id
    
    if cache_dir.exists():
        dicom_files = [f.name for f in cache_dir.glob("*.dcm")]
        return CacheStatus(
            patient_id=patient_id,
            cached=True,
            cache_path=str(cache_dir),
            dicom_files=dicom_files
        )
    else:
        return CacheStatus(
            patient_id=patient_id,
            cached=False
        )

@app.delete("/api/cache/{patient_id}")
async def clear_cache(patient_id: str):
    """Clear cached DICOM files for a patient"""
    cache_dir = Path(CONFIG["dicom_cache_dir"]) / patient_id
    
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
        return {"success": True, "message": f"Cache cleared for {patient_id}"}
    else:
        return {"success": True, "message": f"No cache found for {patient_id}"}

@app.get("/health")
async def health_check() -> HealthStatus:
    """Health check endpoint"""
    import datetime
    
    # Check Orthanc connection
    orthanc_connected = False
    if orthanc:
        try:
            orthanc.get_system_info()
            orthanc_connected = True
        except:
            pass
    
    # Check GCS availability
    gcs_available = None
    if gcs_handler:
        try:
            gcs_available = gcs_handler.test_connection()
        except:
            gcs_available = False
    
    return HealthStatus(
        status="healthy",
        orthanc_connected=orthanc_connected,
        gcs_available=gcs_available,
        cache_dir=CONFIG["dicom_cache_dir"],
        timestamp=datetime.datetime.now().isoformat()
    )

# ==================== Catch-all for React Router ====================

@app.get("/{path:path}")
async def serve_react_routes(path: str):
    """Serve React SPA for all non-API routes"""
    # Don't interfere with API routes or static assets
    if path.startswith("api/") or path.startswith("health") or path.startswith("static/") or path.startswith("assets/"):
        raise HTTPException(status_code=404, detail="Not found")

    # Serve React app for all other routes
    index_path = API_DIR / "static" / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    # Fallback to original HTML
    fallback_path = API_DIR / "static" / "fallback" / "index.html"
    if fallback_path.exists():
        return FileResponse(fallback_path)
    raise HTTPException(status_code=404, detail="Frontend not found")

# ==================== Development Server ====================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
