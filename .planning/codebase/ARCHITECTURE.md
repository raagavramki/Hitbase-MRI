# Architecture

**Analysis Date:** 2026-01-20

## Pattern Overview

**Overall:** Modular ML Pipeline with PACS Integration

**Key Characteristics:**
- Separation of training, inference, and deployment concerns
- MONAI-based medical imaging pipeline (SwinUNETR transformer architecture)
- Hardware-aware configuration with automatic profile detection
- Cloud-native design supporting GCP Vertex AI and GCS
- DICOM/PACS bridge for clinical workflow integration

## Layers

**Data Layer:**
- Purpose: BraTS dataset indexing, loading, and transformation
- Location: `code/data_handling.py`
- Contains: Subject indexing, MONAI transforms, DataLoader configuration
- Depends on: MONAI transforms, pandas for metadata, sklearn for train/val split
- Used by: Training loop, inference pipeline

**Model Layer:**
- Purpose: Neural network architecture definition and checkpoint management
- Location: `code/models.py`
- Contains: SwinUNETR factory, model loading, parameter summary utilities
- Depends on: MONAI SwinUNETR implementation
- Used by: Training, inference, API inference endpoints

**Training Engine:**
- Purpose: Orchestrate model training with hardware optimization
- Location: `code/training.py`
- Contains: Trainer class (epoch loop, validation, checkpointing, metrics), gradient accumulation, mixed precision support
- Depends on: Model layer, loss functions, metrics calculator, logging utilities
- Used by: Main training script

**Training Orchestrator:**
- Purpose: Entry point for training with environment detection and configuration
- Location: `code/train.py`
- Contains: Hardware detection (H100/A100/consumer GPUs), TrainingConfig class, optimizer/scheduler factories, WandB integration, GCP/Vertex AI detection
- Depends on: All other training components, GCS handler, Vertex AI utilities
- Used by: Shell scripts, manual invocation, Vertex AI jobs

**Inference Pipeline:**
- Purpose: Run predictions on new MRI scans
- Location: `code/inference.py`
- Contains: BraTSInference class, sliding window inference, NIfTI I/O, per-subject metrics computation
- Depends on: Model layer, data transforms, metrics
- Used by: Manual inference scripts, API endpoints (future)

**Loss & Metrics:**
- Purpose: Evaluation and optimization objectives
- Location: `code/losses.py`, `code/metrics.py`
- Contains: DiceCE loss, Dice metric, Hausdorff distance (HD95), post-processing
- Depends on: MONAI metrics/losses
- Used by: Training engine, validation loop, inference metrics

**Logging & Checkpointing:**
- Purpose: Experiment tracking, model persistence, early stopping
- Location: `code/logging_utils.py`
- Contains: Checkpoint save/load, EarlyStopping, learning rate utilities, time formatting
- Depends on: WandB (optional), GCS handler (optional)
- Used by: Training engine

**Cloud Integration Layer:**
- Purpose: GCP integration for cloud training and inference
- Location: `code/gcs_handle.py`, `code/vertex_ai_utils.py`
- Contains: GCS data prefetch/upload, Vertex AI metric reporting, environment detection
- Depends on: google-cloud-storage SDK
- Used by: Training orchestrator, inference pipeline

**API Layer:**
- Purpose: REST API for DICOM conversion and PACS integration
- Location: `api/main.py`
- Contains: FastAPI endpoints (patient listing, study requests, cache management)
- Depends on: DICOM converter, Orthanc client
- Used by: Frontend UI, external integrations

**DICOM Bridge:**
- Purpose: Convert NIfTI (BraTS format) to DICOM for PACS/OHIF
- Location: `api/dicom_converter.py`, `api/orthanc_client.py`
- Contains: NIfTI→DICOM conversion with geometry preservation, Orthanc upload client
- Depends on: pydicom, nibabel, highdicom
- Used by: API layer

**PACS Infrastructure:**
- Purpose: Medical imaging viewer and storage
- Location: `pacs-bridge/docker-compose.yml`
- Contains: Orthanc PACS server, OHIF viewer, nginx proxy
- Depends on: Docker containers
- Used by: API uploads, clinical visualization

## Data Flow

**Training Flow:**

1. `train.py` detects hardware (GPU type, VRAM) and applies optimal config (batch size, workers, feature size)
2. GCP detection: checks for Vertex AI or GCS environment, enables cloud mode if detected
3. `data_handling.py` indexes BraTS directories into DataFrame (subject_id → file paths)
4. Train/val split (80/20) with stratification support
5. MONAI transforms applied: LoadImaged → Orientation → Spacing → Normalize → RandCrop (training) or full volume (validation)
6. DataLoader with configurable workers, prefetch, pin_memory (auto-disabled in containers)
7. `training.py` Trainer runs epoch loop:
   - Forward pass with autocast (mixed precision)
   - Backward pass with gradient accumulation (effective batch size = batch_size × accumulation_steps)
   - Validation every N epochs with sliding window inference
   - Checkpoint best/last/periodic models
   - Early stopping based on val_dice
8. Metrics logged to WandB and/or Vertex AI
9. Checkpoints saved locally and uploaded to GCS (if enabled)

**Inference Flow:**

1. `inference.py` loads checkpoint from local path or GCS URI
2. Indexes subjects from data directory (validation or test set)
3. For each subject:
   - Preprocess with same transforms as training (no augmentation)
   - Sliding window inference with overlap (roi_size=128³, overlap=0.5)
   - Post-process predictions (remove small ET regions)
   - Save as NIfTI in `output_dir/masks/`
   - If ground truth exists: compute per-subject Dice, write to metrics.csv
4. Upload results to GCS if enabled

**DICOM/PACS Flow:**

1. User selects patient via API endpoint `/api/patients`
2. POST `/api/request-study` with patient_id
3. API checks cache (`dicom_cache/`), if exists return immediately
4. If not cached: `dicom_converter.py` reads 4 NIfTI modalities (T1, T1c, T2, FLAIR)
5. Extracts affine matrix from NIfTI header
6. Creates 4 DICOM MR series with correct ImagePositionPatient, ImageOrientationPatient
7. Optionally runs inference to generate segmentation mask
8. Converts mask to DICOM SEG with segment metadata (ET=red, SNFH=yellow, etc.)
9. Uploads all DICOM files to Orthanc via REST API
10. OHIF viewer loads study from Orthanc DICOMweb endpoint
11. User toggles segmentation overlay in OHIF

**State Management:**
- Training state: TrainingConfig dataclass + checkpoint dictionaries
- Inference state: Stateless (model loaded per run)
- API state: Filesystem cache + Orthanc persistent storage

## Key Abstractions

**TrainingConfig:**
- Purpose: Centralized hyperparameter management
- Examples: `code/train.py` (lines 204-318)
- Pattern: Dataclass with hardware-specific overrides via `apply_hardware_profile()`

**Trainer:**
- Purpose: Encapsulate training loop logic
- Examples: `code/training.py` (class Trainer, lines 40-535)
- Pattern: Stateful trainer with hooks for validation, checkpointing, WandB logging

**BraTSInference:**
- Purpose: Encapsulate inference pipeline
- Examples: `code/inference.py` (class BraTSInference, lines 33-494)
- Pattern: Stateful inference with model caching, preprocessing pipeline

**MetricsCalculator:**
- Purpose: Unified interface for BraTS metrics (Dice, HD95)
- Examples: `code/metrics.py` (class MetricsCalculator, lines 19-120)
- Pattern: Wrapper around MONAI metrics with post-processing transforms

**GCSDataHandler:**
- Purpose: Abstract GCS operations (prefetch, upload, checkpoint sync)
- Examples: `code/gcs_handle.py`
- Pattern: Client wrapper with local caching and parallel downloads

## Entry Points

**Training Entry Point:**
- Location: `code/train.py` (main function, line 445)
- Triggers: Direct invocation (`python train.py`), shell script (`code/run.sh`), Vertex AI custom job
- Responsibilities: Parse args, detect environment (local/GCP/Vertex), configure hardware profile, initialize WandB, create model/optimizer/trainer, run training loop

**Inference Entry Point:**
- Location: `code/inference.py` (run_inference_from_checkpoint, line 588)
- Triggers: Direct invocation (`python inference.py --checkpoint ... --data_dir ...`)
- Responsibilities: Load checkpoint (local or GCS), index subjects, run predictions, compute metrics if labels available, save outputs

**API Entry Point:**
- Location: `api/main.py` (FastAPI app, line 44)
- Triggers: Uvicorn server (`uvicorn main:app`), Docker container
- Responsibilities: Serve REST endpoints for patient listing, DICOM conversion, Orthanc integration

**PACS Entry Point:**
- Location: `pacs-bridge/docker-compose.yml`
- Triggers: `docker-compose up`
- Responsibilities: Launch Orthanc (DICOM storage), OHIF (viewer), nginx (CORS proxy)

## Error Handling

**Strategy:** Defensive validation with fail-fast on critical errors, graceful degradation on optional features

**Patterns:**
- Training: Try/catch in epoch loop, checkpoint on crash, early stopping on divergence
- Inference: Continue on per-subject errors (log and skip), validate checkpoint loading
- API: HTTPException with status codes (404 for missing patients, 500 for conversion errors)
- DICOM conversion: Validate affine matrix, fallback to identity if NIfTI header corrupt
- DataLoader: Auto-detect safe pin_memory setting, disable in containers to prevent file descriptor crashes

## Cross-Cutting Concerns

**Logging:**
- Training: tqdm progress bars, epoch summaries to console, WandB for metrics/charts
- Inference: tqdm for batch progress, CSV for per-subject metrics
- API: FastAPI default logging, startup banner with config validation

**Validation:**
- Input validation: BraTS directory structure checks (require t1/t1c/t2/t2f files)
- Checkpoint validation: Flexible state dict loading (handles "module." prefix from DDP)
- DICOM validation: UID format checks, geometry matrix non-singularity

**Authentication:**
- Orthanc: Basic auth (configured in orthanc.json)
- API: No auth (localhost only, not production-ready)
- GCS: Application default credentials or service account key

---

*Architecture analysis: 2026-01-20*
