# Step 2: Model Deployment & PACS Integration - Detailed Plan

This document provides a comprehensive roadmap for deploying your trained brain tumor segmentation models into a clinical workflow using PACS integration.

## 🎯 Overview

**Goal**: Create a production-ready system where radiologists can:
1. View MRI scans in their PACS viewer (Orthanc)
2. Trigger AI segmentation with one click
3. View segmentation overlays directly in the PACS viewer
4. Save segmentation results back to PACS
5. Deploy on Google Cloud Platform (GCP) for scalability

## 📋 Architecture Overview

The complete pipeline will look like this:

```
Radiologist Workstation
        ↓
PACS Viewer (Orthanc) ← → FastAPI Backend ← → Segmentation Model (GPU)
        ↓                        ↓                       ↓
View Segmentations         NIfTI ↔ DICOM          Inference Pipeline
        ↓                  Conversion                    ↓
Store in PACS             (dcm2niix, etc.)      Sliding Window + TTA
```

### Components to Build:

1. **FastAPI Backend**: REST API for inference requests
2. **DICOM ↔ NIfTI Conversion**: Format translation layer
3. **Orthanc Integration**: PACS server for viewing and storage
4. **Segmentation Overlay**: RT Structure Sets or Segmentation Objects
5. **GCP Deployment**: Cloud infrastructure for scalability
6. **Web UI** (Optional): Simple interface for non-PACS users

## 🔨 Implementation Steps

### Phase 1: Local Backend Setup (Week 1-2)

#### 1.1 FastAPI Inference Endpoint

Create a REST API that wraps your inference pipeline. This will be the core service that receives imaging data and returns segmentation results.

**File: `api/main.py`**

```python
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
import tempfile
import shutil
from pathlib import Path
from typing import List
import torch

from inference import BraTSInference

app = FastAPI(title="BraTS Segmentation API", version="1.0")

# Load model at startup (singleton pattern)
class ModelSingleton:
    def __init__(self):
        self.model = None
        self.device = None
    
    def load_model(self, checkpoint_path: str):
        """Load model once at startup"""
        if self.model is None:
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            self.model = BraTSInference(
                checkpoint_path=checkpoint_path,
                device=self.device,
            )
            print(f"Model loaded on {self.device}")

model_singleton = ModelSingleton()

@app.on_event("startup")
async def startup_event():
    """Load model when server starts"""
    checkpoint_path = "./checkpoints/best_model.pth"  # Path to your best model
    model_singleton.load_model(checkpoint_path)

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "model_loaded": model_singleton.model is not None,
        "device": str(model_singleton.device)
    }

@app.post("/predict/")
async def predict_segmentation(
    t1: UploadFile = File(...),
    t1ce: UploadFile = File(...),
    t2: UploadFile = File(...),
    flair: UploadFile = File(...),
    use_tta: bool = False,
):
    """
    Run segmentation on uploaded MRI modalities.
    
    This endpoint:
    1. Receives 4 MRI modalities as NIfTI files
    2. Runs inference with your trained model
    3. Returns the segmentation mask as NIfTI
    
    Args:
        t1, t1ce, t2, flair: MRI modality files (.nii.gz)
        use_tta: Whether to use test-time augmentation (slower but more accurate)
    
    Returns:
        Segmentation mask as .nii.gz file
    """
    try:
        # Create temporary directory for processing
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            
            # Save uploaded files
            modalities = {"t1": t1, "t1ce": t1ce, "t2": t2, "flair": flair}
            file_paths = {}
            
            for modality_name, file_obj in modalities.items():
                save_path = tmpdir / f"{modality_name}.nii.gz"
                with open(save_path, "wb") as f:
                    shutil.copyfileobj(file_obj.file, f)
                file_paths[modality_name] = str(save_path)
            
            # Create subject dictionary
            subject = {
                "subject_id": "temp_inference",
                **file_paths
            }
            
            # Run inference
            output_path = tmpdir / "output"
            output_path.mkdir()
            
            model_singleton.model.predict_subjects(
                subjects=[subject],
                output_dir=str(output_path),
                use_tta=use_tta,
            )
            
            # Return the segmentation file
            result_file = output_path / "temp_inference_seg.nii.gz"
            if not result_file.exists():
                raise HTTPException(status_code=500, detail="Segmentation failed")
            
            # Copy to a persistent location for response
            response_file = tmpdir / "result.nii.gz"
            shutil.copy(result_file, response_file)
            
            return FileResponse(
                response_file,
                media_type="application/gzip",
                filename="segmentation.nii.gz"
            )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Inference failed: {str(e)}")

@app.post("/predict_from_dicom/")
async def predict_from_dicom(
    dicom_files: List[UploadFile] = File(...),
    use_tta: bool = False,
):
    """
    Run segmentation on uploaded DICOM files.
    
    This endpoint:
    1. Receives DICOM files for all 4 modalities
    2. Converts DICOM → NIfTI
    3. Runs inference
    4. Converts segmentation back to DICOM (RT Structure or Segmentation Object)
    5. Returns DICOM segmentation
    
    This is the primary endpoint for PACS integration.
    """
    # Implementation in Phase 2
    raise HTTPException(status_code=501, detail="DICOM endpoint coming in Phase 2")
```

**To run the API:**
```bash
pip install fastapi uvicorn python-multipart
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

**Test the API:**
```bash
# Test health check
curl http://localhost:8000/

# Test prediction (with actual files)
curl -X POST http://localhost:8000/predict/ \
  -F "t1=@path/to/t1.nii.gz" \
  -F "t1ce=@path/to/t1ce.nii.gz" \
  -F "t2=@path/to/t2.nii.gz" \
  -F "flair=@path/to/flair.nii.gz" \
  -F "use_tta=false" \
  --output segmentation.nii.gz
```

#### 1.2 DICOM ↔ NIfTI Conversion

Medical imaging workflows use DICOM format, but your model works with NIfTI. You need bidirectional conversion.

**For DICOM → NIfTI:**
Use `dcm2niix` (Chris Rorden's tool, industry standard):

```bash
# Install
apt-get install dcm2niix  # Linux
brew install dcm2niix     # Mac

# Convert a DICOM series to NIfTI
dcm2niix -o output_dir -f output_name input_dicom_dir/
```

**For NIfTI → DICOM (Segmentation):**

Option A: **RT Structure Set** (older, widely compatible)
```python
import pydicom
from rt_utils import RTStructBuilder

# Create RT Structure Set from CT/MR reference
rtstruct = RTStructBuilder.create_new(dicom_series_path="path/to/dicoms")

# Add segmentation mask for each tumor region
rtstruct.add_roi(
    mask=tumor_mask,  # 3D numpy array
    name="Whole Tumor",
    color=[255, 0, 0]  # Red
)

rtstruct.add_roi(
    mask=enhancing_tumor_mask,
    name="Enhancing Tumor",
    color=[0, 255, 0]  # Green
)

# Save
rtstruct.save("output_rtstruct.dcm")
```

Option B: **DICOM Segmentation Object** (newer, better for volumes)
```python
import pydicom
from pydicom.sr.codedict import codes
import highdicom as hd

# Create segmentation object
seg = hd.seg.Segmentation(
    source_images=dicom_images,  # List of pydicom datasets
    pixel_array=segmentation_mask,  # Your 3D segmentation
    segmentation_type=hd.seg.SegmentationTypeValues.BINARY,
    segment_descriptions=[
        hd.seg.SegmentDescription(
            segment_number=1,
            segment_label="Whole Tumor",
            segmented_property_category=codes.SCT.Neoplasm,
            segmented_property_type=codes.SCT.Tumor,
            algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
            algorithm_identification=hd.AlgorithmIdentificationSequence(
                name="SwinUNETR",
                version="1.0",
                family=codes.cid7162.ArtificialIntelligence
            )
        ),
        # Add more segment descriptions for ET, TC, etc.
    ],
    series_instance_uid=hd.UID(),
    series_number=100,
    sop_instance_uid=hd.UID(),
    instance_number=1,
    manufacturer="YourInstitution",
    manufacturer_model_name="BraTS-SwinUNETR",
    software_versions="1.0",
    device_serial_number="001"
)

# Save
seg.save_as("segmentation.dcm")
```

**Recommended**: Use DICOM Segmentation Objects for better integration with modern viewers.

### Phase 2: PACS Integration with Orthanc (Week 3-4)

#### 2.1 Orthanc Setup

Orthanc is an open-source PACS server that's perfect for development and small clinical deployments.

**Install with Docker:**
```bash
# Create docker-compose.yml
cat > docker-compose.yml << 'EOF'
version: '3'
services:
  orthanc:
    image: jodogne/orthanc-plugins:latest
    ports:
      - "4242:4242"  # DICOM protocol
      - "8042:8042"  # Web interface
    volumes:
      - ./orthanc-db:/var/lib/orthanc/db
      - ./orthanc.json:/etc/orthanc/orthanc.json
    environment:
      - ORTHANC_NAME=BraTS PACS
EOF

# Create orthanc.json config
cat > orthanc.json << 'EOF'
{
  "Name": "BraTS PACS",
  "RemoteAccessAllowed": true,
  "AuthenticationEnabled": false,
  "DicomModalities": {},
  "Plugins": ["/usr/share/orthanc/plugins"]
}
EOF

# Start Orthanc
docker-compose up -d

# Access web interface at: http://localhost:8042
```

#### 2.2 Integrate FastAPI with Orthanc

Add an endpoint that:
1. Receives a study UID from the radiologist
2. Fetches DICOM images from Orthanc
3. Runs segmentation
4. Stores result back in Orthanc

**Update `api/main.py`:**

```python
import requests
from pyorthanc import Orthanc, Study

# Configure Orthanc connection
ORTHANC_URL = "http://localhost:8042"
orthanc_client = Orthanc(ORTHANC_URL)

@app.post("/segment_study/")
async def segment_study(
    study_uid: str,
    use_tta: bool = False,
):
    """
    Run segmentation on a study in Orthanc PACS.
    
    Workflow:
    1. Fetch study from Orthanc using Study UID
    2. Download relevant series (T1, T1CE, T2, FLAIR)
    3. Convert DICOM → NIfTI
    4. Run segmentation
    5. Convert segmentation to DICOM Segmentation Object
    6. Store result back in Orthanc
    7. Return study URL for viewing
    
    Args:
        study_uid: DICOM Study Instance UID
        use_tta: Use test-time augmentation
    
    Returns:
        URL to view results in Orthanc viewer
    """
    try:
        # 1. Fetch study from Orthanc
        study = Study(study_uid, orthanc_client)
        
        # 2. Identify and download series for each modality
        # (Implementation details: need to match series descriptions to modalities)
        # This requires parsing DICOM tags to identify T1, T1CE, T2, FLAIR
        
        # 3. Convert to NIfTI (use dcm2niix subprocess)
        
        # 4. Run inference
        
        # 5. Convert to DICOM segmentation
        
        # 6. Upload to Orthanc
        
        # 7. Return viewer URL
        return {
            "status": "success",
            "study_uid": study_uid,
            "viewer_url": f"{ORTHANC_URL}/app/explorer.html#study?uuid={study_uid}"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Segmentation failed: {str(e)}")
```

#### 2.3 Viewer Integration

For viewing segmentations overlaid on MRI:

**Option 1: OHIF Viewer** (Modern, web-based)
```bash
# Use OHIF with Orthanc
docker run -p 3000:3000 \
  -e ORTHANC_URL=http://localhost:8042 \
  ohif/viewer:latest
```

**Option 2: Weasis** (Java-based, full-featured)
- Download from weasis.org
- Configure to connect to your Orthanc server
- Supports RT Structure Sets and Segmentation Objects

**Option 3: 3D Slicer** (Most powerful for research)
```python
# Auto-open in Slicer from API
import subprocess

def open_in_slicer(nifti_path, segmentation_path):
    """Open MRI and segmentation in 3D Slicer"""
    slicer_cmd = [
        "/path/to/Slicer",
        "--python-code",
        f"slicer.util.loadVolume('{nifti_path}'); slicer.util.loadSegmentation('{segmentation_path}')"
    ]
    subprocess.Popen(slicer_cmd)
```

### Phase 3: Production Deployment on GCP (Week 5-6)

#### 3.1 Container Setup

Create a production-ready Docker container:

**File: `Dockerfile`**

```dockerfile
FROM nvidia/cuda:12.1.0-cudnn8-runtime-ubuntu22.04

# Install system dependencies
RUN apt-get update && apt-get install -y \
    python3.10 \
    python3-pip \
    dcm2niix \
    && rm -rf /var/lib/apt/lists/*

# Install Python packages
COPY requirements.txt /app/
RUN pip3 install --no-cache-dir -r /app/requirements.txt

# Copy application code
COPY api/ /app/api/
COPY data_handling.py /app/
COPY models.py /app/
COPY inference.py /app/
COPY utils.py /app/
COPY checkpoints/ /app/checkpoints/

WORKDIR /app

# Expose API port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
  CMD curl -f http://localhost:8000/ || exit 1

# Run FastAPI with Gunicorn for production
CMD ["gunicorn", "api.main:app", "-w", "2", "-k", "uvicorn.workers.UvicornWorker", "-b", "0.0.0.0:8000"]
```

Build and test locally:
```bash
docker build -t brats-segmentation:latest .
docker run --gpus all -p 8000:8000 brats-segmentation:latest
```

#### 3.2 GCP Cloud Run Deployment

**Why Cloud Run?**
- Serverless: Auto-scales to zero when not in use
- Pay per request: Cost-effective for clinical workloads
- GPU support: Can attach GPUs for inference

**Steps:**

1. **Push to Google Container Registry**
```bash
# Configure gcloud
gcloud auth login
gcloud config set project YOUR_PROJECT_ID

# Tag and push image
docker tag brats-segmentation:latest gcr.io/YOUR_PROJECT_ID/brats-segmentation:latest
docker push gcr.io/YOUR_PROJECT_ID/brats-segmentation:latest
```

2. **Deploy to Cloud Run with GPU**
```bash
gcloud run deploy brats-segmentation \
  --image gcr.io/YOUR_PROJECT_ID/brats-segmentation:latest \
  --platform managed \
  --region us-central1 \
  --gpu 1 \
  --gpu-type nvidia-l4 \
  --memory 16Gi \
  --cpu 4 \
  --timeout 600 \
  --max-instances 10 \
  --allow-unauthenticated  # Or configure IAM for security
```

3. **Set up Cloud Build for CI/CD**

**File: `cloudbuild.yaml`**
```yaml
steps:
  # Build the container image
  - name: 'gcr.io/cloud-builders/docker'
    args: ['build', '-t', 'gcr.io/$PROJECT_ID/brats-segmentation:$COMMIT_SHA', '.']
  
  # Push to Container Registry
  - name: 'gcr.io/cloud-builders/docker'
    args: ['push', 'gcr.io/$PROJECT_ID/brats-segmentation:$COMMIT_SHA']
  
  # Deploy to Cloud Run
  - name: 'gcr.io/google.com/cloudsdktool/cloud-sdk'
    args:
      - 'run'
      - 'deploy'
      - 'brats-segmentation'
      - '--image=gcr.io/$PROJECT_ID/brats-segmentation:$COMMIT_SHA'
      - '--region=us-central1'
      - '--platform=managed'
      - '--allow-unauthenticated'

images:
  - 'gcr.io/$PROJECT_ID/brats-segmentation:$COMMIT_SHA'
```

Connect to GitHub:
```bash
gcloud builds triggers create github \
  --repo-name=YOUR_REPO \
  --repo-owner=YOUR_GITHUB_USERNAME \
  --branch-pattern="^main$" \
  --build-config=cloudbuild.yaml
```

#### 3.3 Monitoring and Logging

Set up monitoring with Google Cloud:

```python
# Add to your FastAPI app
from google.cloud import logging as cloud_logging
from google.cloud import monitoring_v3

# Initialize Cloud Logging
logging_client = cloud_logging.Client()
logging_client.setup_logging()

# Log each inference request
@app.post("/predict/")
async def predict_segmentation(...):
    import logging
    logger = logging.getLogger(__name__)
    
    logger.info(f"Inference request received: use_tta={use_tta}")
    
    # ... inference code ...
    
    logger.info(f"Inference completed in {elapsed_time:.2f}s")
```

View logs in GCP Console:
```
https://console.cloud.google.com/logs
```

## 🔒 Security Considerations

### Authentication & Authorization

1. **API Key Authentication**
```python
from fastapi import Security, HTTPException
from fastapi.security.api_key import APIKeyHeader

API_KEY = "your-secret-api-key"  # Store in environment variable
api_key_header = APIKeyHeader(name="X-API-Key")

def get_api_key(api_key: str = Security(api_key_header)):
    if api_key != API_KEY:
        raise HTTPException(status_code=403, detail="Invalid API key")
    return api_key

@app.post("/predict/")
async def predict_segmentation(
    ...,
    api_key: str = Depends(get_api_key)
):
    # Protected endpoint
    ...
```

2. **HIPAA Compliance**
- Encrypt data in transit (HTTPS)
- Encrypt data at rest
- Log access and maintain audit trails
- Use Google Cloud's HIPAA-compliant services
- Sign a Business Associate Agreement (BAA) with Google

3. **Rate Limiting**
```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter

@app.post("/predict/")
@limiter.limit("10/minute")  # Max 10 requests per minute per IP
async def predict_segmentation(...):
    ...
```

## 📊 Performance Optimization

### 1. Model Optimization

```python
# Quantize model for faster inference
import torch.quantization

model = torch.quantization.quantize_dynamic(
    model, {torch.nn.Linear}, dtype=torch.qint8
)
```

### 2. Batch Inference

Process multiple patients in parallel:
```python
@app.post("/predict_batch/")
async def predict_batch(studies: List[str]):
    # Process multiple studies in parallel
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(process_study, study_id) for study_id in studies]
        results = [f.result() for f in futures]
    return results
```

### 3. Caching

Cache recent predictions to avoid recomputation:
```python
from functools import lru_cache
import hashlib

@lru_cache(maxsize=100)
def get_segmentation_cached(study_hash: str):
    # Cached segmentation lookup
    ...
```

## 🧪 Testing Strategy

### 1. Unit Tests
```bash
# File: tests/test_api.py
import pytest
from fastapi.testclient import TestClient
from api.main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_predict_endpoint():
    files = {
        "t1": ("t1.nii.gz", open("test_data/t1.nii.gz", "rb")),
        "t1ce": ("t1ce.nii.gz", open("test_data/t1ce.nii.gz", "rb")),
        "t2": ("t2.nii.gz", open("test_data/t2.nii.gz", "rb")),
        "flair": ("flair.nii.gz", open("test_data/flair.nii.gz", "rb")),
    }
    response = client.post("/predict/", files=files)
    assert response.status_code == 200
```

### 2. Integration Tests
- Test DICOM conversion pipeline
- Test Orthanc integration
- Test end-to-end workflow

### 3. Load Testing
```bash
# Using Apache Bench
ab -n 100 -c 10 http://localhost:8000/

# Using Locust for more complex scenarios
pip install locust
# Create locustfile.py with your test scenarios
locust -f locustfile.py
```

## 📈 Success Metrics

Track these metrics for your deployed system:

1. **Performance**
   - Inference time per study (target: <2 minutes)
   - API response time (target: <3 minutes including I/O)
   - Throughput (studies per hour)

2. **Accuracy**
   - Dice score on validation set (target: >0.85)
   - False positive rate (minimize)
   - False negative rate (critical - minimize for safety)

3. **Reliability**
   - Uptime (target: 99.9%)
   - Error rate (target: <1%)
   - Crash rate

4. **Clinical**
   - Time saved per case
   - Radiologist agreement rate
   - Cases flagged for review

## 📝 Documentation for Radiologists

Create user documentation:

**File: `docs/USER_GUIDE.md`**

1. How to upload studies to PACS
2. How to trigger AI segmentation
3. How to view and interpret results
4. How to edit/approve segmentations
5. How to report issues

## 🚀 Next Steps

After completing deployment:

1. **Beta Testing**: Deploy to 2-3 radiologists for feedback
2. **Clinical Validation**: Compare AI vs manual segmentations
3. **Iterate**: Improve based on clinical feedback
4. **Scale**: Expand to more users
5. **Regulatory**: Consider FDA clearance if in US (510(k) pathway)

---

**Estimated Timeline**: 6 weeks for complete deployment
**Key Dependencies**: GCP account, DICOM test data, clinical collaborators for validation

See `ENSEMBLE.md` for Step 3: Building the ensemble approach to minimize false negatives.
