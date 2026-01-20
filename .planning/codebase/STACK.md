# Technology Stack

**Analysis Date:** 2026-01-20

## Languages

**Primary:**
- Python 3.12.9 - Core implementation language for training, inference, and API

**Secondary:**
- JavaScript - Frontend OHIF viewer configuration (`pacs-bridge/ohif-config.js`)
- Bash - Deployment and execution scripts (`code/run.sh`, `deploy_to_gcp.sh`)

## Runtime

**Environment:**
- Python 3.12.9
- PyTorch 2.1.0 with CUDA 12.1 (GPU training)

**Package Manager:**
- pip
- Lockfile: Missing (only requirements.txt files present)

**Container Runtime:**
- Docker - Used for PACS bridge (Orthanc, OHIF, nginx) and GCP deployment

## Frameworks

**Core:**
- PyTorch 2.1.0 - Deep learning framework
- MONAI (via `req.txt`) - Medical imaging AI framework, provides SwinUNETR model
- FastAPI 0.104.1 - REST API framework for DICOM conversion service

**Testing:**
- Not detected - No test framework configuration found

**Build/Dev:**
- Docker - Container builds via `Dockerfile.vertex` and `pacs-bridge/docker-compose.yml`
- Weights & Biases (wandb) - Experiment tracking and training metrics

## Key Dependencies

**Critical:**
- monai - Medical imaging transforms, models (SwinUNETR), and data loaders
- torch - PyTorch deep learning framework
- nibabel 5.1.0 - NIfTI medical image format reading/writing
- pydicom 2.4.3 - DICOM file handling
- highdicom 0.22.0 - DICOM SEG creation for tumor segmentation overlays

**Infrastructure:**
- google-cloud-storage - GCS bucket integration (`code/gcs_handle.py`)
- google-cloud-aiplatform - Vertex AI training and hyperparameter tuning (`code/vertex_ai_utils.py`)
- uvicorn[standard] 0.24.0 - ASGI server for FastAPI
- wandb - Experiment tracking and metrics logging

**Scientific Computing:**
- numpy 1.24.3 - Array operations
- pandas - Data indexing and CSV handling
- scikit-learn - train_test_split for dataset splitting
- matplotlib - Visualization (likely for training plots)

**DICOM/PACS:**
- nii2dcm - NIfTI to DICOM conversion utilities
- requests 2.31.0 - HTTP client for Orthanc communication

## Configuration

**Environment:**
- No .env files detected in repository
- GCP credentials via GOOGLE_APPLICATION_CREDENTIALS (implied by GCS integration)
- Vertex AI environment detection via CLOUD_ML_JOB_ID env var (`code/vertex_ai_utils.py:43`)
- Runtime mode notes in `code/in env file.txt` reference local vs cloud configuration

**Build:**
- `Dockerfile.vertex` - PyTorch 2.1.0-cuda12.1-cudnn8-runtime base for GCP training
- `pacs-bridge/docker-compose.yml` - Orthanc, OHIF, nginx stack
- `vertex_ai_config.yaml` - Vertex AI Vizier hyperparameter tuning config
- `pacs-bridge/orthanc.json` - Orthanc PACS server configuration (ports 8042 HTTP, 4242 DICOM)
- `pacs-bridge/nginx.conf` - CORS proxy configuration for OHIF

## Platform Requirements

**Development:**
- Python 3.12+
- CUDA-capable GPU (recommended for training)
- Docker and Docker Compose (for PACS bridge)
- gcloud CLI (for GCP deployment)

**Production:**
- Google Cloud Platform (primary deployment target)
  - Vertex AI Training (managed jobs)
  - GCS buckets for data storage (`gs://brats-data/`)
  - Container Registry (GCR) for Docker images
  - Compute Engine VMs with GPU (n1-standard-8 + V100 GPU per `vertex_ai_config.yaml:50-52`)
- Local deployment option via Docker Compose for PACS/OHIF stack

---

*Stack analysis: 2026-01-20*
