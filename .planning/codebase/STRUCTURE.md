# Codebase Structure

**Analysis Date:** 2026-01-20

## Directory Layout

```
Hitbase-MRI/
├── code/                       # Core training and inference pipeline
│   ├── models.py               # Model architecture factory
│   ├── train.py                # Training entry point (hardware detection, config)
│   ├── training.py             # Training engine (epoch loop, validation)
│   ├── inference.py            # Inference pipeline (sliding window, metrics)
│   ├── data_handling.py        # BraTS dataset indexing and MONAI loaders
│   ├── losses.py               # Loss functions (DiceCE)
│   ├── metrics.py              # Metrics (Dice, HD95)
│   ├── logging_utils.py        # Checkpointing, early stopping, WandB
│   ├── gcs_handle.py           # GCS integration (data prefetch, checkpoint upload)
│   ├── vertex_ai_utils.py      # Vertex AI environment detection and metrics
│   ├── run.sh                  # Shell wrapper for training
│   ├── checkpoints/            # Saved model weights (local)
│   ├── outputs/                # Training logs and history
│   └── inference/              # Inference outputs (NIfTI masks)
├── api/                        # FastAPI REST service for DICOM integration
│   ├── main.py                 # FastAPI app (endpoints for patient listing, study requests)
│   ├── dicom_converter.py      # NIfTI → DICOM conversion with geometry preservation
│   ├── orthanc_client.py       # Orthanc PACS client (upload, query)
│   ├── test_setup.py           # Integration tests
│   ├── static/                 # Frontend UI (patient selector)
│   └── README.md               # API documentation
├── pacs-bridge/                # PACS infrastructure (Docker)
│   ├── docker-compose.yml      # Orthanc + OHIF + nginx services
│   ├── orthanc.json            # Orthanc PACS configuration
│   ├── reset_orthanc.py        # Utility to clear Orthanc database
│   └── orthanc-db/             # Persistent DICOM storage (ignored)
├── data/                       # BraTS training/validation data (NIfTI)
│   ├── training_data1_v2/      # Training subjects
│   └── training_data_additional/ # Additional training data
├── dicom_cache/                # DICOM conversion cache (ignored)
├── frontend/                   # (Unused) Frontend placeholder
├── .planning/                  # GSD codebase analysis (this file)
│   └── codebase/
│       ├── ARCHITECTURE.md
│       └── STRUCTURE.md
├── CLAUDE.md                   # Project assistant rules (critical reference)
├── README.md                   # Project overview
├── GCP_DEPLOYMENT_GUIDE.md     # GCP/Vertex AI deployment instructions
├── TRAINING_QUICK_START.md     # Training quickstart guide
├── VIEWER_QUICKSTART.md        # OHIF viewer setup guide
├── CODE_STRUCTURE.md           # Original code structure doc
├── documentation.md            # Comprehensive documentation
├── Dockerfile.vertex           # Vertex AI training container
├── vertex_ai_config.yaml       # Vertex AI job configuration
├── deploy_to_gcp.sh            # GCP deployment automation script
└── test_gcs_integration.py     # GCS integration test
```

## Directory Purposes

**code/**
- Purpose: Core ML pipeline (training, inference, data handling)
- Contains: Python modules for all training/inference logic
- Key files: `train.py` (entry point), `training.py` (engine), `inference.py` (prediction), `models.py` (architecture)

**code/checkpoints/**
- Purpose: Saved model weights from training runs
- Contains: PyTorch .pth files (best_model.pth, last_model.pth, epoch_NNN.pth)
- Key files: `base_run2/best_model.pth` (current best model, Dice ~0.777)

**code/outputs/**
- Purpose: Training logs and history CSVs
- Contains: Per-run directories with training_history.csv
- Key files: `{run_name}/training_history.csv` (epoch metrics)

**code/inference/**
- Purpose: Inference outputs (predicted segmentation masks)
- Contains: Subdirectories per inference run with `masks/` folder
- Key files: `{run_name}/masks/{subject_id}_seg.nii.gz`, `metrics.csv`

**api/**
- Purpose: REST API for DICOM conversion and PACS integration
- Contains: FastAPI application, DICOM converters, Orthanc client
- Key files: `main.py` (API server), `dicom_converter.py` (NIfTI→DICOM), `orthanc_client.py` (PACS client)

**pacs-bridge/**
- Purpose: PACS infrastructure via Docker
- Contains: Docker Compose configuration for Orthanc + OHIF + nginx
- Key files: `docker-compose.yml` (service definitions), `orthanc.json` (PACS config)

**data/**
- Purpose: BraTS dataset storage (NIfTI format)
- Contains: Per-subject directories with 4 MR modalities + segmentation mask
- Key files: `training_data1_v2/BraTS-GLI-*/{subject}-t1n.nii.gz, -t1c.nii.gz, -t2w.nii.gz, -t2f.nii.gz, -seg.nii.gz`

**dicom_cache/**
- Purpose: Cache for NIfTI→DICOM conversions
- Contains: Per-patient DICOM series (not committed to git)
- Generated: Yes
- Committed: No (.gitignore)

**.planning/codebase/**
- Purpose: GSD codebase analysis for future Claude instances
- Contains: Architecture and structure documentation
- Key files: `ARCHITECTURE.md`, `STRUCTURE.md`

## Key File Locations

**Entry Points:**
- `code/train.py`: Training entry point (hardware detection, config, WandB, GCP integration)
- `code/inference.py`: Inference entry point (sliding window prediction, metrics)
- `api/main.py`: API entry point (FastAPI server)
- `pacs-bridge/docker-compose.yml`: PACS stack entry point

**Configuration:**
- `CLAUDE.md`: Project assistant rules (defines all refactoring constraints)
- `code/train.py` (TrainingConfig class, lines 204-318): Hyperparameter configuration
- `vertex_ai_config.yaml`: Vertex AI job specification
- `pacs-bridge/orthanc.json`: Orthanc PACS configuration

**Core Logic:**
- `code/models.py`: SwinUNETR model factory and checkpoint loading
- `code/training.py`: Trainer class (epoch loop, validation, checkpointing)
- `code/data_handling.py`: BraTS dataset indexing, MONAI transforms, DataLoader creation
- `code/losses.py`: DiceCE loss function
- `code/metrics.py`: Dice and HD95 metrics calculation
- `api/dicom_converter.py`: NIfTI→DICOM conversion logic

**Testing:**
- `api/test_setup.py`: API integration tests
- `test_gcs_integration.py`: GCS integration tests
- `test_single_conversion.py`: Single-patient DICOM conversion test

## Naming Conventions

**Files:**
- Python modules: `snake_case.py` (e.g., `data_handling.py`, `logging_utils.py`)
- Scripts: `snake_case.sh` (e.g., `deploy_to_gcp.sh`, `run.sh`)
- Documentation: `SCREAMING_SNAKE_CASE.md` (e.g., `TRAINING_QUICK_START.md`)
- Config files: `lowercase.yaml`, `lowercase.json` (e.g., `vertex_ai_config.yaml`, `orthanc.json`)

**Directories:**
- Code modules: `lowercase` (e.g., `code/`, `api/`, `pacs-bridge/`)
- Data directories: `snake_case` (e.g., `training_data1_v2/`, `dicom_cache/`)
- BraTS subjects: `BraTS-{COHORT}-{ID}-{SESSION}` (e.g., `BraTS-GLI-00005-100`)

**Functions:**
- Public API: `snake_case` (e.g., `create_model()`, `run_inference_from_checkpoint()`)
- Private helpers: `_snake_case` (e.g., `_load_state_dict_flex()`, `_build_subject_row()`)

**Classes:**
- PascalCase (e.g., `TrainingConfig`, `BraTSInference`, `MetricsCalculator`)

**Variables:**
- snake_case throughout (e.g., `train_loader`, `val_metrics`, `checkpoint_path`)

## Where to Add New Code

**New Model Architecture:**
- Implementation: `code/models.py` (add to `create_model()` factory)
- Tests: Verify in `train.py` with `--config base` on small dataset

**New Loss Function:**
- Implementation: `code/losses.py` (add to `create_loss_function()` factory)
- Integration: Update `TrainingConfig.loss_type` in `code/train.py`

**New Data Augmentation:**
- Implementation: `code/data_handling.py` (add to `get_base_transforms()`, augmented mode)
- Testing: Run with `--config aug` flag

**New Metric:**
- Implementation: `code/metrics.py` (add to `MetricsCalculator.__call__()`)
- Integration: Update `training.py` validation loop to compute and log new metric

**New API Endpoint:**
- Implementation: `api/main.py` (add FastAPI route with `@app.get()` or `@app.post()`)
- Testing: Add test case to `api/test_setup.py`

**New DICOM Conversion Feature:**
- Implementation: `api/dicom_converter.py` (modify conversion pipeline)
- Testing: Use `test_single_conversion.py` to verify outputs

**GCP/Cloud Feature:**
- GCS integration: `code/gcs_handle.py`
- Vertex AI integration: `code/vertex_ai_utils.py`
- Deployment config: `vertex_ai_config.yaml`, `Dockerfile.vertex`

**Utilities:**
- Shared helpers: Add to appropriate module (`logging_utils.py`, `metrics.py`, etc.)
- New utility module: Create in `code/` with descriptive name (e.g., `visualization_utils.py`)

## Special Directories

**code/wandb/**
- Purpose: Weights & Biases run artifacts
- Generated: Yes (by WandB during training)
- Committed: No (.gitignore)

**code/__pycache__/**
- Purpose: Python bytecode cache
- Generated: Yes (by Python interpreter)
- Committed: No (.gitignore)

**pacs-bridge/orthanc-db/**
- Purpose: Orthanc DICOM database (persistent storage)
- Generated: Yes (by Orthanc container)
- Committed: No (Docker volume)

**data/**
- Purpose: BraTS training/validation datasets
- Generated: No (downloaded from BraTS challenge)
- Committed: No (too large, .gitignore)

**dicom_cache/**
- Purpose: Converted DICOM files (API cache)
- Generated: Yes (by API on first request)
- Committed: No (.gitignore)

**frontend/**
- Purpose: Placeholder for future React/Vue UI
- Generated: No
- Committed: Yes (currently minimal)

**.planning/**
- Purpose: GSD codebase analysis for orchestrator
- Generated: Yes (by `/gsd:map-codebase` command)
- Committed: Should be (helps future planning)

## File Path Patterns

**BraTS Subject Data:**
- Input modalities: `data/{split}/BraTS-{COHORT}-{ID}-{SESSION}/BraTS-{COHORT}-{ID}-{SESSION}-{modality}.nii.gz`
- Example: `data/training_data1_v2/BraTS-GLI-00005-100/BraTS-GLI-00005-100-t1n.nii.gz`
- Modalities: `t1n` (T1), `t1c` (T1 contrast-enhanced), `t2w` (T2-weighted), `t2f` (T2-FLAIR)
- Ground truth: `{subject}-seg.nii.gz` (4 tumor region labels)

**Checkpoints:**
- Best model: `code/checkpoints/{run_name}/best_model.pth`
- Last epoch: `code/checkpoints/{run_name}/last_model.pth`
- Periodic: `code/checkpoints/{run_name}/epoch_{NNN}.pth`

**Inference Outputs:**
- Masks: `code/inference/{run_name}/masks/{subject_id}_seg.nii.gz`
- Metrics: `code/inference/{run_name}/metrics.csv`

**DICOM Cache:**
- Per-patient: `dicom_cache/{subject_id}/`
- MR series: `{subject_id}_{modality}_{instance:04d}.dcm`
- Segmentation: `segmentation.dcm` (DICOM SEG object)

**GCS Paths (when enabled):**
- Training data: `gs://{bucket}/training/{subject_id}/`
- Validation data: `gs://{bucket}/validation/{subject_id}/`
- Checkpoints: `gs://{bucket}/model_weights/{checkpoint_name}.pth`
- Inference outputs: `gs://{bucket}/inference_masks/{subject_id}_seg.nii.gz`

## Import Patterns

**Internal module imports (within code/):**
```python
from data_handling import prepare_brats_data, create_data_loaders
from models import create_model, print_model_summary
from losses import create_loss_function
from training import create_trainer
from metrics import MetricsCalculator
from logging_utils import EarlyStopping, save_checkpoint
```

**API imports (within api/):**
```python
from dicom_converter import convert_patient_to_dicom
from orthanc_client import OrthancClient
```

**External library imports:**
```python
import torch
import torch.nn as nn
from monai.networks.nets import SwinUNETR
from monai.transforms import Compose, LoadImaged, ...
from monai.data import Dataset, CacheDataset, DataLoader
import nibabel as nib
import pydicom
from fastapi import FastAPI, HTTPException
```

## Navigation Tips

**To find where a model is trained:**
1. Start at `code/train.py` (entry point)
2. Look at `create_model()` call (line ~635)
3. Follow to `code/models.py` → `create_model()` factory
4. Follow to `code/training.py` → `Trainer.train()` method

**To find where metrics are computed:**
1. Start at `code/training.py` → `Trainer.validate()` method (line ~225)
2. Look at `self.metrics_calc()` call (line ~291)
3. Follow to `code/metrics.py` → `MetricsCalculator.__call__()`

**To find where checkpoints are saved:**
1. Start at `code/training.py` → `Trainer.train()` method (line ~372)
2. Look at `save_checkpoint()` calls (lines ~473, 507)
3. Follow to `code/logging_utils.py` → `save_checkpoint()` function

**To find where DICOM conversion happens:**
1. Start at `api/main.py` → `/api/request-study` endpoint (line ~205)
2. Look at `convert_patient_to_dicom()` call (line ~242)
3. Follow to `api/dicom_converter.py` → `convert_patient_to_dicom()` function

**To understand data flow:**
1. Read `ARCHITECTURE.md` (this directory) → Data Flow section
2. Trace from `code/train.py` main() → through training loop
3. Or trace from `code/inference.py` run_inference_from_checkpoint()

---

*Structure analysis: 2026-01-20*
