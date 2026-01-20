# External Integrations

**Analysis Date:** 2026-01-20

## APIs & External Services

**Google Cloud Platform:**
- Google Cloud Storage (GCS) - Data and checkpoint storage
  - SDK/Client: google-cloud-storage
  - Implementation: `code/gcs_handle.py`
  - Buckets: `gs://brats-data/` (training, validation, inference_masks, model_weights)
  - Auth: GOOGLE_APPLICATION_CREDENTIALS environment variable (standard GCP auth)
  - Auto-detection: `detect_gcp_environment()` checks GCE metadata server at http://metadata.google.internal

- Vertex AI - Managed training and hyperparameter tuning
  - SDK/Client: google-cloud-aiplatform
  - Implementation: `code/vertex_ai_utils.py`
  - Environment detection: CLOUD_ML_JOB_ID environment variable
  - Metrics reporting: `report_metric_to_vizier()` for hyperparameter optimization
  - Configuration: `vertex_ai_config.yaml` (20 trials, V100 GPU, n1-standard-8)

**Weights & Biases (wandb):**
- Experiment tracking and metrics logging
  - SDK/Client: wandb package
  - Usage: Optional (graceful degradation if not installed per `code/train.py:44-48`)
  - Logging: Training/validation metrics via `self.wandb_run.log()` in `code/training.py:220-221`
  - Project name: brats-2024-segmentation (referenced in codebase)

**Orthanc PACS:**
- DICOM storage and DICOMweb server (self-hosted)
  - Client: `api/orthanc_client.py` (REST API wrapper)
  - Base URL: http://localhost:8042
  - Endpoints: `/instances` (C-STORE), `/dicom-web` (DICOMweb), `/wado` (WADO)
  - Authentication: Disabled (AuthenticationEnabled: false in `pacs-bridge/orthanc.json:7`)

## Data Storage

**Databases:**
- Orthanc embedded database
  - Type: Embedded SQLite (default) or PostgreSQL
  - Connection: Local volume mount at `./orthanc-db:/var/lib/orthanc/db`
  - Purpose: DICOM study/series/instance metadata storage

**File Storage:**
- Google Cloud Storage (cloud)
  - Training data: `gs://brats-data/training/`
  - Validation data: `gs://brats-data/validation/`
  - Inference masks: `gs://brats-data/inference_masks/`
  - Model checkpoints: `gs://brats-data/model_weights/`
  - Upload methods: `upload_file()`, `upload_directory()` in `code/gcs_handle.py`
  - Download methods: `download_checkpoint()`, `download_all_subjects()` (8 parallel workers)

- Local filesystem (development)
  - Data directory: `data/` (local development mode)
  - Checkpoints: `code/checkpoints/`
  - Outputs: `code/outputs/`
  - Inference cache: `code/inference/`
  - DICOM cache: `dicom_cache/`
  - GCP VM optimization: Local SSD cache at `/mnt/disks/training-cache` for 10x faster I/O

**Caching:**
- MONAI CacheDataset - In-memory preprocessing cache for training data (`code/data_handling.py`)
- Local SSD cache - GCP VM optimization via `get_optimal_cache_dir()` in `code/gcs_handle.py`

## Authentication & Identity

**Auth Provider:**
- Google Cloud IAM (for GCP resources)
  - Implementation: Service account credentials via GOOGLE_APPLICATION_CREDENTIALS
  - Scopes: Cloud Storage read/write, Vertex AI training
  - Auto-detection: `detect_gcp_environment()` queries metadata server

- Orthanc: No authentication (local development only, disabled in `pacs-bridge/orthanc.json:7`)

## Monitoring & Observability

**Error Tracking:**
- None - No external error tracking service integrated

**Logs:**
- Python logging module (`code/logging_utils.py`, `code/gcs_handle.py`, `code/vertex_ai_utils.py`)
- Training logs: CSV files (`training_history.csv`) uploaded to GCS
- Console output: Captured to terminal logs in `code/run.sh:37`
- Vertex AI: Training logs automatically captured by Vertex AI platform

**Metrics:**
- Weights & Biases - Training/validation metrics dashboards (optional)
- Vertex AI Vizier - Hyperparameter tuning metric reporting (`report_metric_to_vizier()`)
- CSV history files - Local training metrics persistence

## CI/CD & Deployment

**Hosting:**
- Google Cloud Platform (production)
  - Vertex AI Training - Managed training jobs
  - Compute Engine - GPU VMs for training
  - Container Registry (GCR) - Docker image storage at `gcr.io/{PROJECT_ID}/brats-training:latest`
  - Machine type: n1-standard-8 (8 vCPUs, 30GB RAM)
  - Accelerator: NVIDIA Tesla V100 (16GB)

- Local development - Docker Compose for PACS bridge

**CI Pipeline:**
- None - Manual deployment via `deploy_to_gcp.sh` script

**Deployment process:**
1. Build Docker image: `docker build -f Dockerfile.vertex`
2. Push to GCR: `docker push gcr.io/{PROJECT_ID}/brats-training:latest`
3. Submit Vertex AI job or create GCP VM via `deploy_to_gcp.sh`

## Environment Configuration

**Required env vars (GCP deployment):**
- GOOGLE_APPLICATION_CREDENTIALS - Path to service account JSON key
- CLOUD_ML_JOB_ID - Set automatically by Vertex AI (for environment detection)

**Optional env vars:**
- WANDB_API_KEY - Weights & Biases authentication (if using experiment tracking)

**Secrets location:**
- GCP credentials: Local JSON keyfile (not committed to repo)
- No .env files detected in repository

## Webhooks & Callbacks

**Incoming:**
- None - No webhook endpoints detected

**Outgoing:**
- Vertex AI metrics callbacks - `VertexAICallback` class in `code/vertex_ai_utils.py:88`
  - Reports validation metrics to Vizier after each epoch
  - Triggered by trainer during validation phase
  - Endpoint: Vertex AI internal API (handled by SDK)

- Orthanc C-STORE - DICOM image push from `api/orthanc_client.py`
  - Endpoint: http://localhost:8042/instances
  - Method: POST (multipart/related with DICOM files)
  - Triggered by: `api/main.py` after NIfTI→DICOM conversion

## External Infrastructure

**PACS Bridge (Docker Compose):**
- Orthanc (jodogne/orthanc-plugins:latest)
  - Ports: 8042 (HTTP/DICOMweb), 4242 (DICOM C-STORE)
  - Network: pacs-net bridge network
  - Volumes: `./orthanc-db` (persistent DICOM storage)

- Nginx (nginx:alpine)
  - Port: 8080 (CORS proxy for OHIF)
  - Purpose: Add CORS headers to Orthanc responses
  - Config: `pacs-bridge/nginx.conf`

- OHIF Viewer (ohif/viewer:latest)
  - Port: 3010 (web UI)
  - Config: `pacs-bridge/ohif-config.js`
  - DICOMweb endpoints: http://localhost:8080/dicom-web, /wado

**DICOM Standards:**
- DICOM C-STORE (port 4242) - Image storage protocol
- DICOMweb (WADO-RS, QIDO-RS, STOW-RS) - Web-based DICOM access
- DICOM SEG - Segmentation objects created via highdicom library

---

*Integration audit: 2026-01-20*
