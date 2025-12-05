# AI-MRI Brain Tumor Segmentation Pipeline - Comprehensive Documentation

## Table of Contents

1. [Overview](#overview)
2. [Part I – Training Stack (Status: Complete)](#part-i--training-stack-status-complete)
3. [System Architecture](#system-architecture)
4. [Complete Pipeline Flow](#complete-pipeline-flow)
5. [Module-by-Module Breakdown](#module-by-module-breakdown)
6. [SwinUNETR Architecture Deep Dive](#swinunetr-architecture-deep-dive)
7. [DICOM-NIfTI Conversion](#dicom-nifti-conversion)
8. [Design Choices & Parameter Justifications](#design-choices--parameter-justifications)
9. [Known Issues & Future Improvements](#known-issues--future-improvements)
10. [Environment Setup](#environment-setup)
11. [Usage Guide](#usage-guide)
12. [Part II – API, Frontend & PACS Stack](#part-ii--api-frontend--pacs-stack)
13. [Deployment Modes: Local vs GCS](#deployment-modes-local-vs-gcs)
14. [File Reference](#file-reference)
15. [Conclusion](#conclusion)

---

## Overview

This codebase implements a complete end-to-end pipeline for brain tumor segmentation from MRI scans using deep learning. The system processes multi-modal MRI data (T1, T1c, T2, FLAIR), trains a SwinUNETR model to segment tumor regions, and provides a clinical interface for visualization through DICOM-compatible viewers.

### Key Capabilities

- **Training**: Automated training pipeline with hardware-aware optimization
- **Inference**: Sliding window inference with test-time augmentation
- **DICOM Integration**: NIfTI ↔ DICOM conversion for clinical workflows
- **Visualization**: OHIF viewer integration via Orthanc PACS
- **Metrics**: BraTS-compliant evaluation (Dice, HD95)

### Target Application

Brain tumor segmentation for glioma patients, specifically:
- **Enhancing Tumor (ET)** - Label 4, Red
- **FLAIR Hyperintensity (SNFH)** - Label 2, Yellow  
- **Non-Enhancing Tumor Core (NETC)** - Label 1, Green
- **Resection Cavity (RC)** - Label 3, Blue
- **Background** - Label 0

---

## Part I – Training Stack (Status: Complete)

All model development work described in Sections 3–9 has been implemented and validated end-to-end. The training subsystem now provides:

- **Automated hardware-tuned training** via `train.py` (profile auto-detection, gradient accumulation, checkpointing).
- **Robust data ingestion** with BraTS directory indexing, stratified splits, and MONAI transforms covering normalization plus stochastic augmentations.
- **SwinUNETR baseline** locked at `feature_size=48`, BF16/FP16 mixed precision, Dice+CE loss, and HD95-aware validation.
- **Repeatable inference parity** through shared transforms, sliding-window validation, and deterministic post-processing (ET voxel pruning).
- **Monitoring & resilience** via WandB-ready logging, early stopping (patience 25), cached checkpoints (best/last/periodic), and detailed usage guides.

Nothing further is pending on the training side; the current focus is deploying the trained checkpoints through the viewer stack documented in Part II.

---

## System Architecture

### High-Level Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                        INPUT LAYER                              │
│  BraTS NIfTI Files (4 modalities + ground truth segmentation)  │
│  - T1-weighted (t1n)                                            │
│  - T1-weighted with contrast (t1c)                             │
│  - T2-weighted (t2w)                                           │
│  - T2-FLAIR (t2f)                                               │
│  - Segmentation mask (seg)                                       │
└───────────────────────┬─────────────────────────────────────────┘
                        │
                        ↓
┌─────────────────────────────────────────────────────────────────┐
│                    DATA PROCESSING LAYER                        │
│  ┌──────────────────┐  ┌──────────────────┐  ┌─────────────────┐ │
│  │ data_handling.py │→ │ MONAI Transforms │→ │ DataLoader      │ │
│  │ - Index subjects │  │ - Orientation    │  │ - Multi-worker  │ │
│  │ - Train/Val split│  │ - Resampling     │  │ - Caching       │ │
│  │ - Create loaders │  │ - Normalization  │  │ - Augmentation  │ │
│  └──────────────────┘  │ - Augmentation   │  └─────────────────┘ │
│                        └──────────────────┘                      │
└───────────────────────┬─────────────────────────────────────────┘
                        │
                        ↓
┌─────────────────────────────────────────────────────────────────┐
│                      TRAINING LAYER                             │
│  ┌──────────────┐  ┌──────────────┐  ┌─────────────────────┐ │
│  │ train.py     │→ │ training.py  │→ │ models.py           │ │
│  │ - Hardware    │  │ - Train loop │  │ - SwinUNETR         │ │
│  │   detection  │  │ - Validation │  │ - Feature size: 48  │ │
│  │ - Config      │  │ - Metrics    │  │ - Checkpointing     │ │
│  │ - WandB       │  │ - Early stop │  │                     │ │
│  └──────────────┘  └──────────────┘  └─────────────────────┘ │
│         │                  │                    │               │
│         └──────────────────┴──────────────────────┘               │
│                        │                                         │
│         ┌─────────────┴─────────────┐                          │
│         │                           │                           │
│  ┌──────────────┐          ┌──────────────┐                   │
│  │ losses.py    │          │ metrics.py    │                   │
│  │ - Dice+CE    │          │ - Dice Score │                   │
│  │ - λ=0.5/0.5 │          │ - HD95       │                   │
│  └──────────────┘          └──────────────┘                   │
└───────────────────────┬─────────────────────────────────────────┘
                        │
                        ↓
┌─────────────────────────────────────────────────────────────────┐
│                    INFERENCE LAYER                              │
│  ┌──────────────┐  ┌──────────────┐  ┌─────────────────────┐ │
│  │ inference.py │→ │ Sliding Window│→ │ Post-processing     │ │
│  │ - Load model │  │ - ROI: 128³   │  │ - Remove small ET   │ │
│  │ - TTA support│  │ - Overlap: 50%│  │ - Save NIfTI        │ │
│  └──────────────┘  └──────────────┘  └─────────────────────┘ │
└───────────────────────┬─────────────────────────────────────────┘
                        │
                        ↓
┌─────────────────────────────────────────────────────────────────┐
│                   DICOM CONVERSION LAYER                        │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────┐ │
│  │ dicom_converter  │→ │ Orthanc Client   │→ │ DICOM Cache   │ │
│  │ - NIfTI→DICOM    │  │ - Upload to PACS │  │ - Per patient │ │
│  │ - Geometry extract│  │ - Study metadata │  │ - Persistent │ │
│  │ - SEG encoding   │  │                   │  │               │ │
│  └──────────────────┘  └──────────────────┘  └──────────────┘ │
└───────────────────────┬─────────────────────────────────────────┘
                        │
                        ↓
┌─────────────────────────────────────────────────────────────────┐
│                      VISUALIZATION LAYER                        │
│  ┌──────────────┐  ┌──────────────┐  ┌─────────────────────┐ │
│  │ FastAPI      │→ │ Orthanc PACS  │→ │ OHIF Viewer         │ │
│  │ - REST API   │  │ - DICOMweb    │  │ - Multi-viewport    │ │
│  │ - Patient UI │  │ - Storage     │  │ - Segmentation     │ │
│  │ - Caching    │  │               │  │   overlay          │ │
│  └──────────────┘  └──────────────┘  └─────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

### Component Interaction Flow

```
Training Phase:
  NIfTI Data → data_handling.py → DataLoader → training.py → SwinUNETR → losses.py → metrics.py → Checkpoint

Inference Phase:
  NIfTI Data → inference.py → SwinUNETR → Post-process → NIfTI Output

Clinical Workflow:
  NIfTI Output → dicom_converter.py → DICOM Files → orthanc_client.py → Orthanc PACS → OHIF Viewer
```

---

## Complete Pipeline Flow

### Training Pipeline (End-to-End)

1. **Data Discovery** (`data_handling.py::index_subjects`)
   - Scans data directories for BraTS-format subjects
   - Each subject must have: `{id}-t1n.nii.gz`, `{id}-t1c.nii.gz`, `{id}-t2w.nii.gz`, `{id}-t2f.nii.gz`, `{id}-seg.nii.gz`
   - Returns pandas DataFrame with file paths

2. **Data Splitting** (`data_handling.py::prepare_brats_data`)
   - Stratified train/validation split (default: 80/20)
   - Ensures balanced distribution across datasets
   - Returns separate DataFrames for train/val

3. **Data Loading** (`data_handling.py::create_data_loaders`)
   - Creates MONAI Dataset with transform pipeline
   - **Training transforms**: Orientation, resampling, intensity normalization, augmentation (flip, rotate, noise, etc.)
   - **Validation transforms**: Same as training but no augmentation
   - Returns PyTorch DataLoader with multi-worker support

4. **Model Creation** (`models.py::create_model`)
   - Instantiates SwinUNETR with specified configuration
   - Default: `feature_size=48`, `in_channels=4`, `out_channels=5`
   - Applies gradient checkpointing if enabled (memory optimization)

5. **Training Loop** (`training.py::Trainer`)
   - **Forward pass**: Model predicts segmentation logits
   - **Loss computation**: Combined Dice+CE loss
   - **Backward pass**: Gradient accumulation for effective large batch
   - **Optimization**: AdamW optimizer with cosine annealing scheduler
   - **Validation**: Sliding window inference on validation set
   - **Metrics**: Dice score and HD95 calculation
   - **Checkpointing**: Saves best/last/periodic checkpoints
   - **Early stopping**: Monitors validation Dice, stops if no improvement

6. **Output**: Trained model checkpoint (`.pth` file)

### Inference Pipeline (End-to-End)

1. **Model Loading** (`inference.py::BraTSInference.__init__`)
   - Loads checkpoint using `models.py::get_model_for_inference`
   - Handles flexible checkpoint formats (handles "model_state_dict", "state_dict", or direct state dict)
   - Sets model to evaluation mode

2. **Data Preprocessing** (`inference.py::preprocess_subject`)
   - Applies same transforms as training (orientation, resampling, normalization)
   - No augmentation (deterministic inference)

3. **Sliding Window Inference** (`inference.py::predict_single`)
   - Divides full-resolution image into overlapping patches (128×128×128)
   - Processes each patch through model
   - Combines predictions with overlap handling
   - Optional test-time augmentation (flip averaging)

4. **Post-processing** (`metrics.py::post_process_predictions`)
   - Removes small Enhancing Tumor regions (<200 voxels) - common false positives
   - Converts logits to integer labels via argmax

5. **Output Saving** (`inference.py::save_prediction`)
   - Saves as NIfTI file with original geometry preserved
   - Filename: `{subject_id}_seg.nii.gz`

### DICOM Conversion Pipeline (End-to-End)

1. **NIfTI Loading** (`dicom_converter.py::nifti_to_dicom_series`)
   - Loads NIfTI file using nibabel
   - Extracts image data and affine transformation matrix

2. **Geometry Extraction** (`dicom_converter.py::extract_dicom_geometry`)
   - Extracts pixel spacing from affine matrix (in-plane resolution)
   - Extracts slice thickness (through-plane resolution)
   - Computes ImageOrientationPatient (direction cosines)
   - Computes ImagePositionPatient (slice position in 3D space)

3. **DICOM File Creation** (`dicom_converter.py::nifti_to_dicom_series`)
   - Creates one DICOM file per slice
   - Sets required DICOM tags:
     - Patient/Study/Series identifiers
     - FrameOfReferenceUID (same for all series of one patient)
     - Geometry tags (position, orientation, spacing)
     - Modality-specific tags (MR Image Storage)

4. **Segmentation Encoding** (`dicom_converter.py::create_dicom_seg`)
   - Uses highdicom library for DICOM SEG standard compliance
   - Encodes 4 segments with canonical colors:
     - ET: Red [255, 0, 0]
     - SNFH: Yellow [255, 255, 0]
     - NETC: Green [0, 255, 0]
     - RC: Blue [0, 0, 255]
   - Creates SegmentDescription with proper coding

5. **Orthanc Upload** (`orthanc_client.py::upload_dicom_directory`)
   - Uploads all DICOM files to Orthanc PACS via REST API
   - Orthanc automatically organizes into Study/Series hierarchy

6. **OHIF Visualization**
   - OHIF queries Orthanc via DICOMweb (QIDO-RS, WADO-RS)
   - Displays MR series with segmentation overlay
   - User can toggle individual segments

---

## Module-by-Module Breakdown

### Core Training Modules

#### `train.py` - Main Entry Point

**Purpose**: Orchestrates entire training pipeline, hardware detection, configuration management.

**Key Functions**:
- `detect_hardware()`: Auto-detects GPU type, VRAM, CPU cores
- `classify_hardware_profile()`: Classifies into profiles (h100, a100, consumer_*, cpu)
- `apply_hardware_profile()`: Sets optimal hyperparameters per profile
- `main()`: Main training orchestration

**Hardware Profiles**:
| Profile | VRAM | Batch Size | Accum Steps | Eff. Batch | Feature Size | Workers |
|---------|------|------------|-------------|------------|--------------|---------|
| h100 | 80GB+ | 2 | 4 | 8 | 48 | 8 |
| a100 | 40GB | 2 | 2 | 4 | 48 | 6 |
| consumer_high | 16-24GB | 1 | 4 | 4 | 48 | 4 |
| consumer_mid | 8-12GB | 1 | 4 | 4 | 48 | 2 |
| consumer_low | 4-8GB | 1 | 8 | 8 | 24 | 1 |
| cpu | N/A | 1 | 1 | 1 | 24 | 0 |

**Design Choice**: Hardware auto-detection prevents manual configuration errors and optimizes for available resources.

#### `training.py` - Training Loop Engine

**Purpose**: Implements core training and validation logic.

**Key Classes**:
- `Trainer`: Main training class with epoch loop, validation, checkpointing

**Key Methods**:
- `train_epoch()`: Single epoch training with gradient accumulation
- `validate()`: Validation with sliding window inference
- `train()`: Full multi-epoch training loop with early stopping

**Gradient Accumulation**:
- Effective batch size = `batch_size × accumulation_steps`
- Allows large effective batches on limited VRAM
- Gradients accumulated over N steps before optimizer update

**Mixed Precision**:
- Uses `torch.cuda.amp.autocast()` for FP16/BF16
- H100 natively supports BF16 (faster than FP16)
- GradScaler prevents gradient underflow

**Design Choice**: Sliding window validation ensures accurate metrics on full-resolution images, matching inference behavior.

#### `data_handling.py` - Data Pipeline

**Purpose**: Data loading, preprocessing, and augmentation.

**Key Functions**:
- `index_subjects()`: Scans directories for BraTS data
- `prepare_brats_data()`: Index + train/val split
- `get_base_transforms()`: MONAI transform pipeline factory
- `create_data_loaders()`: PyTorch DataLoader factory

**Transform Pipeline (Training)**:
1. `LoadImaged`: Load NIfTI files
2. `EnsureChannelFirstd`: Add channel dimension
3. `Orientationd`: Standardize to RAS+ orientation
4. `Spacingd`: Resample to consistent spacing (1.0×1.0×1.0 mm)
5. `NormalizeIntensityd`: Z-score normalization per modality
6. `RandFlipd`: Random flips (axis 0, 1, 2)
7. `RandRotate90d`: Random 90° rotations
8. `RandScaleIntensityd`: Random intensity scaling
9. `RandShiftIntensityd`: Random intensity shifts
10. `RandGaussianNoised`: Random noise injection
11. `RandGaussianSmoothd`: Random smoothing
12. `RandAdjustContrastd`: Random contrast adjustment
13. `RandSpatialCropd`: Random crop to ROI size (128×128×128)
14. `ConcatItemsd`: Concatenate 4 modalities into single tensor
15. `EnsureTyped`: Convert to torch tensor

**Transform Pipeline (Validation/Inference)**:
- Same as training but **no augmentation** (deterministic)
- No random crops (uses center crop or full image)

**DataLoader Configuration**:
- `pin_memory=False` for multi-worker (prevents crashes in containers)
- `persistent_workers=True` for efficiency (keeps workers alive)
- `prefetch_factor=2` for optimal throughput

**Design Choice**: Disabling `pin_memory` in multi-worker scenarios prevents "Pin memory thread exited unexpectedly" errors common in Docker/Kubernetes environments.

#### `models.py` - Model Management

**Purpose**: Model creation and checkpoint handling.

**Key Functions**:
- `create_model()`: Creates SwinUNETR model
- `print_model_summary()`: Prints parameter count
- `get_model_for_inference()`: Loads model from checkpoint
- `_load_state_dict_flex()`: Handles different checkpoint formats

**Model Configuration**:
```python
SwinUNETR(
    in_channels=4,        # T1, T1c, T2, FLAIR
    out_channels=5,      # Background + 4 tumor regions
    feature_size=48,     # Base feature dimension
    drop_rate=0.0,       # No dropout
    attn_drop_rate=0.0,  # No attention dropout
    dropout_path_rate=0.0, # No path dropout
    use_checkpoint=True, # Gradient checkpointing (memory saving)
)
```

**Design Choice**: `feature_size=48` balances model capacity and memory usage. Larger (96) improves accuracy but requires more VRAM. Smaller (24) fits on consumer GPUs but reduces accuracy.

#### `losses.py` - Loss Functions

**Purpose**: Loss function definitions for training.

**Key Classes**:
- `CombinedLoss`: Weighted combination of Dice + Cross-Entropy

**Loss Configuration**:
```python
DiceCELoss(
    include_background=False,  # Exclude background from Dice
    to_onehot_y=True,          # Convert labels to one-hot
    softmax=True,              # Apply softmax to predictions
    squared_pred=True,        # Square predictions in Dice
    lambda_dice=0.5,          # 50% Dice loss
    lambda_ce=0.5,            # 50% CE loss
)
```

**Why Combined Loss?**:
- **Dice Loss**: Directly optimizes overlap metric (what we care about), handles class imbalance well
- **Cross-Entropy Loss**: Provides stable gradients, handles hard negatives
- **Combination**: Better than either alone (validated in medical imaging literature)

**Design Choice**: Equal weighting (0.5/0.5) is standard for medical segmentation. Can be tuned if one component dominates.

#### `metrics.py` - Metrics Calculation

**Purpose**: Evaluation metrics for segmentation.

**Key Classes**:
- `MetricsCalculator`: Unified interface for Dice and HD95

**Metrics**:
- **Dice Score**: Overlap between prediction and ground truth
  - Formula: `2|A ∩ B| / (|A| + |B|)`
  - Range: 0 (no overlap) to 1 (perfect overlap)
  - Computed per-class and averaged

- **Hausdorff Distance 95**: 95th percentile of surface distances
  - Measures boundary accuracy
  - Computationally expensive, used sparingly
  - Lower is better (0 = perfect)

**Post-processing**:
- `post_process_predictions()`: Removes small ET regions (<200 voxels)
- Rationale: Small ET regions are often false positives in BraTS evaluation

**Design Choice**: HD95 computed only during validation (not every batch) due to computational cost.

#### `logging_utils.py` - Training Utilities

**Purpose**: Logging, checkpointing, early stopping.

**Key Classes**:
- `EarlyStopping`: Monitors validation metric, stops when plateau detected

**Early Stopping Configuration**:
- `patience=25`: Wait 25 epochs for improvement
- `min_delta=0.001`: Minimum 0.1% Dice improvement to count
- `mode='max'`: Maximize Dice score

**Checkpointing Strategy**:
1. **Best model**: Saved when validation Dice improves (for inference)
2. **Last model**: Saved every epoch (for resuming)
3. **Periodic checkpoints**: Saved every N epochs (default: 5)

**Design Choice**: Early stopping saves 70-90% compute cost by stopping when model plateaus, rather than running full 300 epochs.

#### `inference.py` - Inference Pipeline

**Purpose**: Run inference on new scans.

**Key Classes**:
- `BraTSInference`: Complete inference workflow

**Sliding Window Configuration**:
- `roi_size=(128, 128, 128)`: Patch size (matches training)
- `overlap=0.5`: 50% overlap between patches (higher = more accurate but slower)
- `sw_batch_size=2`: Batch size for sliding window (processes 2 patches in parallel)

**Test-Time Augmentation (TTA)**:
- Flips image along D, H, W axes
- Averages predictions from all flips
- Improves accuracy by ~1-2% Dice
- 4× slower (8× if all combinations)

**Design Choice**: 50% overlap balances accuracy and speed. Higher overlap (75%) improves accuracy but significantly slower.

### API & DICOM Modules

#### `api/main.py` - FastAPI Backend

**Purpose**: REST API for patient selection and DICOM conversion.

**Key Endpoints**:
- `GET /api/patients`: List all available patients
- `POST /api/request-study`: Convert NIfTI to DICOM and upload to Orthanc
- `GET /api/cache/status`: Check cache statistics
- `DELETE /api/cache/{patient_id}`: Clear patient cache

**Caching Logic**:
- First request: Converts NIfTI → DICOM (~30-60s), saves to cache
- Subsequent requests: Uses cached DICOM (<1s), uploads to Orthanc if needed

**Design Choice**: Caching prevents redundant conversions, significantly improving response time for repeated requests.

#### `api/dicom_converter.py` - DICOM Conversion

**Purpose**: Converts NIfTI files to DICOM format.

**Key Functions**:
- `nifti_to_dicom_series()`: Converts single MR modality to DICOM series
- `create_dicom_seg()`: Converts segmentation to DICOM SEG
- `convert_patient_to_dicom()`: Main orchestrator

**Geometry Handling**:
- Extracts pixel spacing, slice thickness from NIfTI affine matrix
- Converts to DICOM tags: `ImagePositionPatient`, `ImageOrientationPatient`
- Ensures consistent `FrameOfReferenceUID` for all series (required for overlay alignment)

**UID Generation**:
- Deterministic UIDs based on SHA256 hash of patient ID
- Same patient always gets same UIDs (reproducibility)
- Format: `1.2.826.0.1.3680043.8.498.{hash}`

**Design Choice**: Deterministic UIDs ensure reproducibility and prevent duplicate studies in PACS.

#### `api/orthanc_client.py` - Orthanc Interface

**Purpose**: Interface with Orthanc PACS server.

**Key Methods**:
- `upload_dicom_file()`: Upload single DICOM file
- `upload_dicom_directory()`: Batch upload all .dcm files
- `study_exists()`: Check if study already in Orthanc
- `health_check()`: Verify Orthanc is reachable

**Design Choice**: Batch upload is more efficient than individual file uploads, reducing API calls.

---

## SwinUNETR Architecture Deep Dive

### What is SwinUNETR?

SwinUNETR (Swin Transformer-based UNet with Residual connections) is a 3D medical image segmentation architecture that combines:
- **Swin Transformer**: Vision transformer with shifted windows for efficient self-attention
- **U-Net**: Encoder-decoder architecture with skip connections
- **3D Convolutions**: Native 3D processing for volumetric medical images

### Why SwinUNETR for Brain Tumor Segmentation?

1. **Self-Attention Mechanism**: Captures long-range dependencies in 3D space, crucial for large tumors
2. **Multi-Scale Features**: Hierarchical feature extraction at multiple resolutions
3. **Efficient**: Shifted window attention reduces computational cost vs. full self-attention
4. **Proven Performance**: State-of-the-art on BraTS 2021 challenge

### Architecture Details

#### Encoder (Swin Transformer)

```
Input: (B, 4, D, H, W)  # 4 modalities
  ↓
Patch Embedding: Divide into 3D patches (2×2×2)
  ↓
Stage 1: Swin Transformer Block × 2
  - Window size: 7×7×7
  - Feature size: 48
  - Output: (B, 48, D/2, H/2, W/2)
  ↓
Stage 2: Swin Transformer Block × 2
  - Window size: 7×7×7
  - Feature size: 96
  - Output: (B, 96, D/4, H/4, W/4)
  ↓
Stage 3: Swin Transformer Block × 2
  - Window size: 7×7×7
  - Feature size: 192
  - Output: (B, 192, D/8, H/8, W/8)
  ↓
Stage 4: Swin Transformer Block × 2
  - Window size: 7×7×7
  - Feature size: 384
  - Output: (B, 384, D/16, H/16, W/16)
```

**Key Components**:
- **Shifted Window Attention**: Alternates between regular and shifted windows to enable cross-window connections
- **Layer Normalization**: Applied before attention and MLP
- **Residual Connections**: Skip connections for gradient flow

#### Bottleneck

- Deepest feature representation at 1/16 resolution
- Contains most abstract semantic information

#### Decoder (U-Net Style)

```
Bottleneck: (B, 384, D/16, H/16, W/16)
  ↓
Upconv + Skip Connection from Stage 4
  ↓
Decoder Stage 1: (B, 192, D/8, H/8, W/8)
  ↓
Upconv + Skip Connection from Stage 3
  ↓
Decoder Stage 2: (B, 96, D/4, H/4, W/4)
  ↓
Upconv + Skip Connection from Stage 2
  ↓
Decoder Stage 3: (B, 48, D/2, H/2, W/2)
  ↓
Upconv + Skip Connection from Stage 1
  ↓
Final Conv: (B, 5, D, H, W)  # 5 classes
```

**Skip Connections**: Concatenate encoder features with decoder features (preserves fine-grained details)

### How It Works for BraTS Data

1. **Multi-Modal Input**: 4 modalities concatenated along channel dimension
   - Model learns to combine complementary information (T1 shows anatomy, FLAIR shows edema, etc.)

2. **Hierarchical Feature Learning**:
   - Early stages: Low-level features (edges, textures)
   - Middle stages: Mid-level features (tumor boundaries, structures)
   - Late stages: High-level features (tumor regions, semantic classes)

3. **Self-Attention**: Captures relationships between distant voxels
   - Important for large tumors spanning multiple slices
   - Enables context-aware segmentation

4. **Multi-Scale Processing**: Handles tumors of various sizes
   - Small tumors: Detected at high resolution
   - Large tumors: Detected at multiple scales

5. **Skip Connections**: Preserves spatial details
   - Encoder loses spatial resolution (downsampling)
   - Decoder recovers resolution (upsampling)
   - Skip connections provide fine-grained details

### Feature Size Selection

**feature_size=48** (Default):
- **Pros**: Good balance of accuracy and memory
- **Cons**: May be insufficient for very complex cases
- **Memory**: ~12GB VRAM for batch_size=2

**feature_size=96** (High-end GPUs):
- **Pros**: Higher accuracy, better for complex tumors
- **Cons**: Requires 24GB+ VRAM
- **Memory**: ~24GB VRAM for batch_size=2

**feature_size=24** (Consumer GPUs):
- **Pros**: Fits on 8GB VRAM
- **Cons**: Lower accuracy, may miss small tumors
- **Memory**: ~6GB VRAM for batch_size=1

**Design Choice**: Default 48 works well for most cases and fits on A100 (40GB). Can be increased for H100 (80GB) or decreased for consumer GPUs.

### Training Configuration

**ROI Size**: 128×128×128 voxels
- **Rationale**: Balances context (large enough for tumors) and memory (fits in VRAM)
- **Sliding Window**: During inference, processes full-resolution images using overlapping patches

**Gradient Checkpointing**: Enabled by default
- **Trade-off**: Saves 40-50% memory, adds ~20% compute time
- **Rationale**: Allows larger effective batch sizes, crucial for training

---

## DICOM-NIfTI Conversion

### NIfTI to DICOM Conversion

#### Why Convert?

- **Clinical Workflow**: Radiologists use DICOM viewers (OHIF, Weasis, etc.)
- **PACS Integration**: Hospital systems store DICOM format
- **Standardization**: DICOM is the medical imaging standard

#### Conversion Process

**1. Geometry Extraction** (`extract_dicom_geometry`):

```python
# NIfTI affine matrix (4×4) contains:
# - Pixel spacing (in-plane resolution)
# - Slice thickness (through-plane resolution)
# - Image orientation (direction cosines)
# - Image position (3D location of first slice)

pixel_spacing = [norm(affine[:3, 1]), norm(affine[:3, 0])]  # Row, Column
slice_thickness = norm(affine[:3, 2])  # Through-plane
orientation = [row_cosine, col_cosine]  # 6 values
position = affine[:3, 3] + slice_offset  # 3D position
```

**2. DICOM File Creation** (per slice):

```python
# Required DICOM tags:
ds.PatientID = patient_id
ds.StudyInstanceUID = study_uid  # Same for all series
ds.SeriesInstanceUID = series_uid  # Unique per modality
ds.FrameOfReferenceUID = frame_uid  # Same for all series (critical!)
ds.ImagePositionPatient = position  # 3D position
ds.ImageOrientationPatient = orientation  # Direction cosines
ds.PixelSpacing = pixel_spacing  # In-plane resolution
ds.SliceThickness = slice_thickness  # Through-plane resolution
ds.Modality = "MR"
```

**3. Segmentation Encoding** (DICOM SEG):

```python
# Uses highdicom library for compliance
seg = hd.seg.Segmentation(
    source_images=dicom_images,  # Reference MR images
    pixel_array=segmentation_mask,  # 3D segmentation
    segmentation_type=hd.seg.SegmentationTypeValues.BINARY,
    segment_descriptions=[
        SegmentDescription(
            segment_number=1,
            segment_label="Enhancing Tumor",
            segmented_property_category=codes.SCT.Neoplasm,
            segmented_property_type=codes.SCT.Tumor,
            algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
            recommended_display_grayscale_value=128,
            recommended_display_cielab_value=[255, 0, 0],  # Red
        ),
        # ... more segments
    ],
)
```

**Critical Requirements**:
- **FrameOfReferenceUID**: Must be identical for all MR series and SEG (ensures overlay alignment)
- **ImagePositionPatient**: Must be consistent with slice order
- **ImageOrientationPatient**: Must match between series

### DICOM to NIfTI Conversion (Future)

Currently not implemented, but would use:
- **dcm2niix**: Industry-standard tool for DICOM → NIfTI
- **pydicom**: Python library for DICOM reading
- **nibabel**: For NIfTI writing

**Process**:
1. Read DICOM series (multiple .dcm files)
2. Sort by `InstanceNumber` or `ImagePositionPatient`
3. Stack slices into 3D array
4. Extract geometry (spacing, orientation, position)
5. Construct NIfTI affine matrix
6. Save as NIfTI

---

## Design Choices & Parameter Justifications

### Training Hyperparameters

#### Learning Rate: 1e-4 (AdamW)

**Rationale**:
- Standard for medical segmentation (validated in literature)
- Cosine annealing scheduler reduces to 1e-6 over training
- Too high: Training unstable, loss spikes
- Too low: Slow convergence, may not reach optimum

#### Batch Size: 2 (H100), 1 (Consumer)

**Rationale**:
- Limited by VRAM (3D images are memory-intensive)
- Effective batch size = batch_size × accumulation_steps
- H100: 2 × 4 = 8 effective batch size
- Consumer: 1 × 4 = 4 effective batch size

#### Gradient Accumulation Steps: 4

**Rationale**:
- Simulates larger batch size without requiring more VRAM
- Effective batch size of 8 (H100) is optimal for stability
- More steps: Better gradient estimates but slower updates
- Fewer steps: Faster updates but noisier gradients

#### ROI Size: 128×128×128

**Rationale**:
- Large enough to contain entire tumors (most BraTS tumors fit)
- Small enough to fit in VRAM with batch_size=2
- Larger (192³): Better context but requires more VRAM
- Smaller (96³): Fits on consumer GPUs but may miss large tumors

#### Feature Size: 48

**Rationale**:
- Balances model capacity and memory
- 48 features per stage provides sufficient representational power
- Larger (96): Better accuracy but 4× memory
- Smaller (24): Fits on 8GB VRAM but lower accuracy

#### Early Stopping Patience: 25 epochs

**Rationale**:
- Typical convergence: 40-80 epochs
- 25 epochs patience catches plateaus without premature stopping
- Too low: Stops too early, misses convergence
- Too high: Wastes compute on plateaus

#### Dice+CE Loss Weights: 0.5/0.5

**Rationale**:
- Equal weighting is standard for medical segmentation
- Dice directly optimizes overlap (primary metric)
- CE provides stable gradients
- Can be tuned if one component dominates

### Data Augmentation

#### Augmentation Strength

**Training**:
- Random flips (50% probability each axis)
- Random 90° rotations (50% probability)
- Intensity scaling: ±10%
- Intensity shifting: ±0.1
- Gaussian noise: σ=0.1
- Gaussian smoothing: σ=0.5-1.0
- Contrast adjustment: ±20%

**Rationale**:
- Moderate augmentation prevents overfitting
- Too strong: Degrades image quality, hurts training
- Too weak: Insufficient regularization, overfitting

**Validation/Inference**: No augmentation (deterministic)

### Inference Parameters

#### Sliding Window Overlap: 0.5 (50%)

**Rationale**:
- Higher overlap: More accurate but slower
- 50% overlap: Good balance (validated in literature)
- Lower overlap: Faster but may miss boundaries
- Higher overlap (75%): Better accuracy but 2× slower

#### Test-Time Augmentation: Optional

**Rationale**:
- Improves accuracy by ~1-2% Dice
- 4× slower (8× if all combinations)
- Use for final predictions, not during development

#### Post-processing: Remove ET <200 voxels

**Rationale**:
- Small ET regions are often false positives
- BraTS evaluation penalizes false positive ET
- 200 voxels threshold validated on validation set
- Too low: Doesn't remove false positives
- Too high: Removes real small tumors

---

## Known Issues & Future Improvements

### Current Problems

#### 1. Model Performance (Dice Scores)

**Issue**: Current validation Dice: ~0.75-0.82 (target: >0.85)

**Potential Solutions**:
- **Data Ablation Studies**:
  - Test different augmentation strategies
  - Test different loss function weights
  - Test different learning rate schedules
  - Test ensemble methods (average multiple models)
  
- **Architecture Improvements**:
  - Increase feature_size to 96 (if VRAM allows)
  - Try different architectures (nnUNet, SegResNet)
  - Add attention mechanisms to decoder
  
- **Training Improvements**:
  - Longer training (disable early stopping, train to 300 epochs)
  - Learning rate warmup
  - Focal loss for class imbalance
  - Hard negative mining
  
- **Data Improvements**:
  - More training data (if available)
  - Better data augmentation
  - Synthetic data generation
  - Transfer learning from other datasets

#### 2. Server & Conversion Issues

**Issue**: DICOM conversion and Orthanc upload can be slow/unreliable

**Problems**:
- First conversion: 30-60 seconds per patient
- Orthanc upload: 5-10 seconds (network dependent)
- Cache management: No automatic cleanup (disk space grows)
- Error handling: Limited retry logic

**Solutions**:
- **Async Processing**: Convert in background, return immediately
- **Batch Conversion**: Pre-convert entire dataset
- **Caching Strategy**: LRU cache with size limits
- **Retry Logic**: Exponential backoff for Orthanc uploads
- **Progress Tracking**: WebSocket for real-time conversion progress

#### 3. Rendering Issues

**Issue**: Segmentation overlay may not align perfectly in OHIF

**Problems**:
- Geometry extraction from NIfTI affine may be inaccurate
- FrameOfReferenceUID mismatch
- Slice ordering issues
- Color mapping inconsistencies

**Solutions**:
- **Geometry Validation**: Verify DICOM geometry matches NIfTI
- **Alignment Testing**: Visual inspection of overlay alignment
- **DICOM Validation**: Use dcmqi or pydicom validators
- **OHIF Configuration**: Verify segmentation extension settings

#### 4. Memory Issues

**Issue**: Large datasets cause "too many open files" errors

**Current Fix**: CacheDataset disabled by default

**Future Improvements**:
- Implement proper file handle management
- Use memory-mapped files
- Implement dataset streaming

#### 5. Inference Speed

**Issue**: Sliding window inference is slow (~2-5 minutes per case)

**Solutions**:
- **Model Optimization**: Quantization, pruning
- **TensorRT**: GPU acceleration
- **Batch Inference**: Process multiple cases in parallel
- **Reduced Overlap**: Lower overlap for faster inference (with accuracy trade-off)

### Data Ablation Studies Needed

1. **Augmentation Ablation**:
   - Test each augmentation individually
   - Find optimal augmentation combination
   - Test augmentation strength

2. **Loss Function Ablation**:
   - Test Dice-only vs. CE-only vs. Combined
   - Test different weight ratios (0.3/0.7, 0.7/0.3)
   - Test Focal loss, Tversky loss

3. **Architecture Ablation**:
   - Test different feature sizes (24, 48, 96)
   - Test different ROI sizes (96, 128, 192)
   - Test different overlap ratios (0.25, 0.5, 0.75)

4. **Training Ablation**:
   - Test different learning rates (1e-5, 1e-4, 1e-3)
   - Test different schedulers (step, cosine, plateau)
   - Test with/without early stopping

### Future Enhancements

1. **Inference Integration**: Run model on-demand via API
2. **Per-Region Metrics**: Display Dice/HD95 for ET, WT, TC, RC separately
3. **Batch Processing**: Pre-convert entire dataset
4. **Cloud Deployment**: GCP/AWS deployment with auto-scaling
5. **Model Ensembling**: Average predictions from multiple models
6. **Active Learning**: Select most informative cases for annotation
7. **Uncertainty Quantification**: Estimate prediction confidence
8. **3D Visualization**: Web-based 3D rendering of segmentations

---

## Environment Setup

### Prerequisites

- **Python**: 3.8+
- **CUDA**: 11.8+ (for GPU training)
- **Docker**: 20.10+ (for PACS/OHIF)
- **OS**: Linux (recommended) or Windows with WSL2

### Installation Steps

#### 1. Clone Repository

```bash
git clone <repository-url>
cd ai-mri/Hitbase-MRI
```

#### 2. Create Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# OR
venv\Scripts\activate  # Windows
```

#### 3. Install Training Dependencies

```bash
cd code
pip install -r requirements.txt
```

**Key Dependencies**:
- `torch>=2.0`: PyTorch for deep learning
- `monai>=1.2`: Medical imaging transforms and models
- `nibabel>=5.0`: NIfTI file I/O
- `pandas>=1.5`: Data indexing
- `scikit-learn>=1.0`: Train/val split
- `tqdm>=4.0`: Progress bars
- `wandb>=0.15`: Experiment tracking (optional)

#### 4. Install API Dependencies

```bash
cd ../api
pip install -r requirements.txt
```

**Key Dependencies**:
- `fastapi>=0.100`: Web framework
- `uvicorn>=0.20`: ASGI server
- `pydicom>=2.4`: DICOM manipulation
- `highdicom>=0.22`: DICOM SEG encoding
- `nibabel>=5.0`: NIfTI reading
- `requests>=2.30`: HTTP client

#### 5. Setup PACS Infrastructure

```bash
cd ../pacs-bridge
docker-compose up -d
```

This starts:
- **Orthanc PACS**: http://localhost:8042
- **OHIF Viewer**: http://localhost:3010

#### 6. Verify Installation

```bash
# Test training imports
cd code
python -c "import torch; import monai; print('✓ Training dependencies OK')"

# Test API imports
cd ../api
python -c "import fastapi; import pydicom; print('✓ API dependencies OK')"

# Test Docker
docker ps  # Should show orthanc-local and ohif-viewer
```

### Configuration

#### Training Configuration

Edit `code/train.py` to modify:
- Data directories
- Checkpoint paths
- Hyperparameters
- Hardware profiles

#### API Configuration

The API uses environment variables for configuration. Set these before starting the API:

**Local Deployment** (default):
```bash
# Optional: Custom local data directories (colon-separated)
export DATA_DIRS="/path/to/data1:/path/to/data2"

# Optional: Custom cache directory
export DICOM_CACHE_DIR="/tmp/dicom_cache"

# Orthanc URLs (for local development)
export ORTHANC_INTERNAL_URL="http://localhost:8042"
export ORTHANC_URL="http://localhost:8042"
```

**GCS Deployment**:
```bash
# Required: GCS bucket name
export BRATS_BUCKET="brats-data"

# Optional: GCS prefixes (defaults shown)
export BRATS_TRAIN_PREFIX="training/"
export BRATS_VAL_PREFIX="validation/"
export BRATS_VAL_MASKS_PREFIX="inference_masks/masks/"

# Optional: Cache directories
export GCS_CACHE_DIR="/tmp/brats_gcs_cache"
export DICOM_CACHE_DIR="/tmp/dicom_cache"

# Optional: Local fallback directories
export DATA_DIRS="/path/to/local/fallback"

# GCS Authentication (choose one)
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account-key.json"
# OR
gcloud auth application-default login

# Orthanc URLs (for cloud deployment)
export ORTHANC_INTERNAL_URL="http://orthanc:8042"  # Internal service URL
export ORTHANC_URL="https://orthanc.example.com"   # Public browser URL
```

See [Deployment Modes: Local vs GCS](#deployment-modes-local-vs-gcs) for detailed configuration options.

---

## Usage Guide

### Training

#### Quick Start

```bash
cd code
./run.sh my_experiment_name
```

This runs:
1. Training with auto-hardware detection
2. Inference on validation set
3. Packages results into zip file

#### Manual Training

```bash
cd code

# Auto-detect hardware
python train.py --config base --profile auto

# Force specific hardware profile
python train.py --config base --profile h100

# Resume from checkpoint
python train.py --config base --resume_from ./checkpoints/last_model.pth
```

#### Training Options

```bash
python train.py \
    --config base \              # Configuration preset
    --profile auto \              # Hardware profile
    --epochs 100 \                # Max epochs
    --resume_from checkpoint.pth  # Resume training
```

### Inference

#### Basic Inference

```bash
cd code

python inference.py \
    --checkpoint ./checkpoints/best_model.pth \
    --data_dir ../data/validation_data \
    --output_dir ./predictions
```

#### Inference with TTA

```bash
python inference.py \
    --checkpoint ./checkpoints/best_model.pth \
    --data_dir ../data/validation_data \
    --output_dir ./predictions \
    --use_tta
```

### DICOM Viewer

#### Start Services

**Local Deployment**:
```bash
# Terminal 1: Start PACS
cd pacs-bridge
docker-compose up -d

# Terminal 2: Start API (uses local directories by default)
cd api
python main.py
```

**GCS Deployment**:
```bash
# Terminal 1: Start PACS
cd pacs-bridge
docker-compose up -d

# Terminal 2: Configure GCS and start API
cd api
export BRATS_BUCKET="brats-data"
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/key.json"
python main.py
```

#### Access Viewer

1. Open browser: http://localhost:8000/static/index.html
2. Select patient from dropdown (patients loaded from local directories or GCS bucket)
3. Click "Load Study in OHIF"
4. OHIF opens automatically with segmentation overlay

**Note**: For GCS deployment, the first request for each patient downloads NIfTI files from GCS (may take 30-60 seconds). Subsequent requests use cached data and are much faster.

### Monitoring Training

#### Watch Logs

```bash
# Terminal output shows:
# - Training loss per epoch
# - Validation Dice score
# - Early stopping status
# - Checkpoint saves
```

#### WandB Dashboard (if enabled)

```bash
# Training metrics logged to:
# https://wandb.ai/your-project/your-run
```

#### Check Training History

```bash
# After training, check:
cat checkpoints/my_experiment/training_history.csv
```

---

## Part II – API, Frontend & PACS Stack

### Goal & Scope

The viewer stack delivers the trained SwinUNETR outputs to clinicians. It spans a FastAPI backend (`api/`), a lightweight frontend (served via `static/index.html`), and a Dockerized PACS bridge (`pacs-bridge/`) that hosts Orthanc, an Nginx CORS proxy, and the OHIF viewer. Together they convert cached BraTS NIfTI studies into DICOM series plus SEG objects, push them into Orthanc, and launch OHIF with the proper `StudyInstanceUID`.

### Backend Services (`api/`)

- **`main.py`**: FastAPI app exposing `/api/patients`, `/api/request-study`, `/api/cache/*`, `/api/studies/{patient_id}`, `/health`, and auto-mounted docs/UI endpoints. It loads directory paths from the `CONFIG` map, performs cache detection, and calls the conversion/upload helpers.
- **`dicom_converter.py`**: Handles modality-wise DICOM creation, SEG encoding with canonical colors, deterministic UID generation, and cache directory management.
- **`orthanc_client.py`**: Minimal REST+QIDO client that uploads `.dcm` files, checks study existence, and surfaces Orthanc health.
- **Static UI (`static/index.html`)**: Responsive patient selector that hits the FastAPI endpoints directly, tracks cache counts, and opens OHIF via `window.open("http://localhost:3010/viewer?StudyInstanceUIDs=...")`.

### Dockerized PACS Bridge (`pacs-bridge/`)

- `docker-compose.yml` spins up three containers on the `pacs-net` bridge network:
  - `orthanc` (`jodogne/orthanc-plugins`): exposes REST+DICOMweb on `8042`, DIMSE on `4242`, and loads `orthanc.json` (DicomWeb enabled, auth disabled for local testing).
  - `orthanc-nginx`: lightweight proxy that serves Orthanc’s DICOMweb APIs on `http://localhost:8080`, ensuring browser-friendly CORS headers for OHIF.
  - `ohif` (`ohif/viewer:latest`): serves the OHIF 3.x UI on `http://localhost:3010` and consumes the bundled `ohif-config.js`, which points to the proxy endpoints (`qidoRoot/wadoRoot = http://localhost:8080/dicom-web`, `wadoUriRoot = http://localhost:8080/wado`).
- Persistent state lives under `pacs-bridge/orthanc-db/`, so studies survive container restarts. The config files (`orthanc.json`, `nginx.conf`, `ohif-config.js`) are mounted read-only for reproducible deployments.

### Runbook

1. **Start the PACS bridge**
   ```bash
   cd pacs-bridge
   docker-compose up -d
   ```
   Wait for `orthanc`, `orthanc-nginx`, and `ohif` to report healthy via `docker ps`.
2. **Install/refresh API dependencies**
   ```bash
   cd ../api
   pip install -r requirements.txt
   ```
3. **Launch the FastAPI backend + frontend**
   ```bash
   python main.py
   # or: uvicorn main:app --reload --host 0.0.0.0 --port 8000
   ```
4. **Use the UI** at `http://localhost:8000/static/index.html` to select a patient and press “Load Study in OHIF.” The API converts and uploads if needed, then OHIF opens in a new tab.

Batch scripts such as `start_viewer.bat`, `restart_all.bat`, and `stop_viewer.bat` wrap the same commands for Windows operators.

### Important URLs & Ports

| Component | URL / Port | Purpose |
|-----------|------------|---------|
| FastAPI root | `http://localhost:8000/` | Health info + links to docs/UI |
| Patient selector UI | `http://localhost:8000/static/index.html` | Trigger conversions, monitor cache |
| API docs | `http://localhost:8000/docs` | Swagger UI |
| Orthanc REST/DICOMweb | `http://localhost:8042` | Native Orthanc UI (`/app/explorer.html`), REST admin |
| Orthanc via nginx | `http://localhost:8080` | CORS-safe QIDO/WADO endpoints consumed by OHIF |
| OHIF viewer | `http://localhost:3010/viewer?StudyInstanceUIDs=<UID>` | Multi-viewport visualization |

Nginx also proxies `.../dicom-web/studies` so the browser can perform QIDO queries without hitting Orthanc directly on `8042`.

### What Orthanc Shows

- **Web Explorer (`http://localhost:8042/app/explorer.html`)**: Lists studies uploaded via the API, including per-patient hierarchies and SOP instances. Selecting a study reveals the four MR series (T1, T1c, T2, FLAIR) and the generated SEG object.
- **REST endpoints**: `/studies`, `/instances`, `/system` provide JSON diagnostics surfaced in FastAPI’s `/health` and `/api/studies/{patient_id}` responses.
- **Validation**: You can verify uploads by checking `StudyInstanceUID`, `SeriesDescription`, and SEG references to ensure geometric alignment before opening OHIF.

### What OHIF Shows

- **Study list**: Populated automatically using the StudyInstanceUID returned by the API. Each study renders multiple synchronized viewports.
- **Modalities**: All four MR series are accessible via the series browser; users can scroll slices, change layouts, or window/level each modality independently.
- **Segmentation overlay**: The DICOM SEG highlights ET (red), SNFH/FLAIR edema (yellow), NETC (green), and Resection Cavity (blue). Each segment has toggles for visibility and opacity, matching the color definitions encoded in `dicom_converter.py`.
- **Keyboard shortcuts**: Defined in `ohif-config.js` (e.g., `H` flip, `I` invert, arrow keys for slice navigation) to accelerate clinical review.

### Data Flow Recap

```
FastAPI (/api/request-study)
    ↳ dicom_converter.py (NIfTI ➜ DICOM + SEG in dicom_cache/{patient})
    ↳ orthanc_client.upload_dicom_directory()
Orthanc (8042) ⇄ Nginx proxy (8080) ⇄ OHIF viewer (3010)
    ↳ Browser opens http://localhost:3010/viewer?StudyInstanceUIDs=<UID>
    ↳ OHIF fetches series + SEG over DICOMweb and renders overlays
```

Once a patient is converted, subsequent UI requests return instantly by loading metadata from the cache directory and re-uploading to Orthanc only if needed.

---

## Deployment Modes: Local vs GCS

The API backend supports two deployment modes for accessing BraTS data: **Local Deployment** and **GCS (Google Cloud Storage) Deployment**. The system automatically selects the appropriate data source based on configuration and availability.

### Overview

| Feature | Local Deployment | GCS Deployment |
|---------|------------------|----------------|
| **Data Source** | Local file system directories | Google Cloud Storage bucket |
| **Setup Complexity** | Simple (no cloud credentials) | Requires GCS authentication |
| **Scalability** | Limited to local storage | Scales with cloud storage |
| **Network Dependency** | None | Requires internet/GCS access |
| **Use Case** | Development, testing, small datasets | Production, large datasets, cloud infrastructure |

### Local Deployment

Local deployment reads BraTS NIfTI files directly from local file system directories. This is ideal for development, testing, or when working with datasets that fit on local storage.

#### Configuration

Set environment variables or use default paths:

```bash
# Option 1: Use default paths (relative to project root)
# No environment variables needed

# Option 2: Specify custom directories via DATA_DIRS
export DATA_DIRS="/path/to/data1:/path/to/data2:/path/to/data3"
```

**Default Local Directories** (if `DATA_DIRS` not set):
- `Hitbase-MRI/data/training_data1_v2/`
- `Hitbase-MRI/data/training_data_additional/`
- `Hitbase-MRI/data/validation_data/`

#### How It Works

1. **Patient Discovery**: Scans local directories for BraTS patient folders (e.g., `BraTS-GLI-00001-000/`)
2. **Data Access**: Reads NIfTI files directly from local disk
3. **DICOM Conversion**: Converts NIfTI → DICOM using local files
4. **Caching**: DICOM conversions cached in `dicom_cache/` directory

#### Local Deployment Flow

```
Local Directories (data/training_data1_v2/, etc.)
    ↓
FastAPI (/api/patients) → Scans directories → Lists patients
    ↓
FastAPI (/api/request-study) → Reads NIfTI from disk
    ↓
dicom_converter.py → Converts to DICOM → Saves to dicom_cache/
    ↓
orthanc_client.py → Uploads to Orthanc PACS
```

#### Starting Local Deployment

```bash
# 1. Ensure data directories exist
ls data/training_data1_v2/
ls data/validation_data/

# 2. Start PACS bridge (if not already running)
cd pacs-bridge
docker-compose up -d

# 3. Start API (uses local directories by default)
cd ../api
python main.py

# API will log:
# ✗ GCS Not Available (Using local fallback)
# DICOM Cache: /tmp/dicom_cache
```

### GCS Deployment

GCS deployment downloads BraTS data from a Google Cloud Storage bucket on-demand, with local caching for performance. This is ideal for production deployments, cloud infrastructure, or when data is too large for local storage.

#### Prerequisites

1. **GCS Bucket**: BraTS data stored in GCS bucket with organized structure
2. **Authentication**: Google Cloud credentials configured (service account or user credentials)
3. **Python Package**: `google-cloud-storage` installed

#### GCS Bucket Structure

The system expects the following bucket structure:

```
gs://brats-data/
  training/
    BraTS-GLI-00001-000/
      BraTS-GLI-00001-000-t1n.nii.gz
      BraTS-GLI-00001-000-t1c.nii.gz
      BraTS-GLI-00001-000-t2w.nii.gz
      BraTS-GLI-00001-000-t2f.nii.gz
      BraTS-GLI-00001-000-seg.nii.gz  ✓ Segmentation included
  validation/
    BraTS-GLI-00002-000/
      BraTS-GLI-00002-000-t1n.nii.gz
      BraTS-GLI-00002-000-t1c.nii.gz
      BraTS-GLI-00002-000-t2w.nii.gz
      BraTS-GLI-00002-000-t2f.nii.gz  ✗ No segmentation here
  inference_masks/
    masks/
      BraTS-GLI-00002-000-seg.nii.gz  ✓ Validation segmentations
```

#### Configuration

Set environment variables to configure GCS access:

```bash
# Required: GCS bucket name
export BRATS_BUCKET="brats-data"

# Optional: Custom prefixes (defaults shown)
export BRATS_TRAIN_PREFIX="training/"
export BRATS_VAL_PREFIX="validation/"
export BRATS_VAL_MASKS_PREFIX="inference_masks/masks/"

# Optional: Cache directories (defaults shown)
export GCS_CACHE_DIR="/tmp/brats_gcs_cache"
export DICOM_CACHE_DIR="/tmp/dicom_cache"

# Optional: Local fallback directories (used if GCS fails)
export DATA_DIRS="/path/to/local/fallback"
```

#### Authentication

**Option 1: Service Account (Recommended for Production)**

```bash
# Set service account key file
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account-key.json"

# Or use gcloud CLI
gcloud auth activate-service-account --key-file=/path/to/service-account-key.json
```

**Option 2: User Credentials (Development)**

```bash
gcloud auth application-default login
```

**Option 3: Cloud Run (Automatic)**

When deployed on Cloud Run, authentication is handled automatically via the service's IAM role.

#### How It Works

1. **Patient Discovery**: Lists patient IDs from GCS bucket using `list_blobs()` API
2. **On-Demand Download**: Downloads NIfTI files from GCS when requested (cached locally)
3. **Local Caching**: Stores downloaded files in `GCS_CACHE_DIR` for faster subsequent access
4. **DICOM Conversion**: Converts downloaded NIfTI → DICOM (cached separately)
5. **Fallback**: Falls back to local directories if GCS is unavailable

#### GCS Deployment Flow

```
GCS Bucket (gs://brats-data/)
    ↓
FastAPI (/api/patients) → GCSDataHandler.list_patients() → Lists from bucket
    ↓
FastAPI (/api/request-study) → GCSDataHandler.download_patient()
    ↓
Downloads NIfTI files → Caches in GCS_CACHE_DIR
    ↓
dicom_converter.py → Converts to DICOM → Saves to DICOM_CACHE_DIR
    ↓
orthanc_client.py → Uploads to Orthanc PACS
```

#### Starting GCS Deployment

```bash
# 1. Authenticate with GCS
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/key.json"
# OR
gcloud auth application-default login

# 2. Set GCS configuration
export BRATS_BUCKET="brats-data"
export BRATS_TRAIN_PREFIX="training/"
export BRATS_VAL_PREFIX="validation/"

# 3. Start PACS bridge
cd pacs-bridge
docker-compose up -d

# 4. Start API
cd ../api
python main.py

# API will log:
# ✓ GCS Connected: brats-data
# DICOM Cache: /tmp/dicom_cache
# GCS Cache: /tmp/brats_gcs_cache
```

### Hybrid Mode (GCS with Local Fallback)

The system supports **hybrid mode**: it attempts to use GCS first, but falls back to local directories if GCS is unavailable or fails. This provides resilience and flexibility.

#### How Fallback Works

1. **Startup**: System attempts to initialize GCS handler
   - If GCS credentials/config invalid → `gcs_handler = None` (graceful failure)
   - If GCS available → `gcs_handler` initialized successfully

2. **Patient Listing** (`/api/patients`):
   - **First**: Try `gcs_handler.list_patients()` if available
   - **Fallback**: Scan local directories if GCS fails or unavailable

3. **Patient Request** (`/api/request-study`):
   - **First**: Try `gcs_handler.download_patient()` if available
   - **Fallback**: Use local directories if GCS fails or unavailable

#### Configuration for Hybrid Mode

```bash
# GCS configuration (primary)
export BRATS_BUCKET="brats-data"

# Local fallback directories (used if GCS fails)
export DATA_DIRS="/path/to/local/data1:/path/to/local/data2"
```

### Caching Strategy

Both deployment modes use caching to improve performance:

#### DICOM Cache (`DICOM_CACHE_DIR`)

- **Purpose**: Stores converted DICOM files (persists across requests)
- **Location**: `/tmp/dicom_cache` (default) or custom path
- **Structure**: `dicom_cache/{patient_id}/*.dcm`
- **Lifetime**: Persists until manually cleared or container restart
- **Used By**: Both local and GCS deployments

#### GCS Cache (`GCS_CACHE_DIR`)

- **Purpose**: Stores downloaded NIfTI files from GCS (avoids re-downloading)
- **Location**: `/tmp/brats_gcs_cache` (default) or custom path
- **Structure**: `brats_gcs_cache/{dataset}/{patient_id}/*.nii.gz`
- **Lifetime**: Persists until manually cleared or container restart
- **Used By**: GCS deployment only

#### Cache Management

```bash
# Check cache status via API
curl http://localhost:8000/api/cache/status

# Clear specific patient cache
curl -X DELETE http://localhost:8000/api/cache/{patient_id}
```

### Cloud Run Deployment (GCS)

For production deployment on Google Cloud Run:

#### Dockerfile

The `Dockerfile` is configured for Cloud Run:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY api/ ./ 
ENV PORT=8080
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
```

#### Cloud Run Configuration

```bash
# Build and push image
docker build -t gcr.io/PROJECT_ID/brats-api:latest .
docker push gcr.io/PROJECT_ID/brats-api:latest

# Deploy to Cloud Run
gcloud run deploy brats-api \
  --image gcr.io/PROJECT_ID/brats-api:latest \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars BRATS_BUCKET=brats-data \
  --set-env-vars BRATS_TRAIN_PREFIX=training/ \
  --set-env-vars BRATS_VAL_PREFIX=validation/ \
  --set-env-vars DICOM_CACHE_DIR=/tmp/dicom_cache \
  --set-env-vars GCS_CACHE_DIR=/tmp/brats_gcs_cache \
  --set-env-vars ORTHANC_INTERNAL_URL=http://orthanc:8042 \
  --set-env-vars ORTHANC_URL=https://orthanc.example.com
```

#### Orthanc URLs in Cloud

When deploying to cloud, configure two Orthanc URLs:

- **`ORTHANC_INTERNAL_URL`**: Internal service-to-service URL (e.g., `http://orthanc:8042` for Docker networking)
- **`ORTHANC_PUBLIC_URL`**: Public URL accessible from browser (e.g., `https://orthanc.example.com`)

This separation allows:
- Python API to upload DICOMs via internal network (faster, secure)
- Browser/OHIF to fetch DICOMs via public URL (accessible from internet)

### Comparison Summary

| Aspect | Local Deployment | GCS Deployment |
|--------|------------------|----------------|
| **Setup Time** | Minutes | 30+ minutes (GCS setup) |
| **Data Access** | Instant (local disk) | Network-dependent (downloads) |
| **Storage Cost** | Local disk space | GCS storage + egress costs |
| **Scalability** | Limited by disk | Scales with cloud storage |
| **Backup** | Manual | Automatic (GCS durability) |
| **Multi-User** | Single machine | Cloud-accessible |
| **Best For** | Development, testing | Production, cloud infrastructure |

### Troubleshooting

#### Local Deployment Issues

**Problem**: No patients found
- **Solution**: Verify `DATA_DIRS` environment variable or default paths exist
- **Check**: `ls data/training_data1_v2/` shows patient directories

**Problem**: Permission denied reading files
- **Solution**: Ensure API process has read permissions on data directories

#### GCS Deployment Issues

**Problem**: "GCS handler is not available"
- **Solution**: Check GCS credentials: `gcloud auth application-default login`
- **Check**: Verify `BRATS_BUCKET` environment variable is set
- **Verify**: `google-cloud-storage` package is installed

**Problem**: "Failed to connect to GCS"
- **Solution**: Check network connectivity and firewall rules
- **Verify**: Service account has `Storage Object Viewer` role on bucket
- **Check**: Bucket name is correct and accessible

**Problem**: Slow patient listing/download
- **Solution**: Normal for first request (downloads from GCS)
- **Optimize**: Subsequent requests use cache (much faster)
- **Consider**: Pre-warm cache by downloading common patients

---

## File Reference

### Training Code (`code/`)

| File | Purpose | Key Exports |
|------|---------|-------------|
| `train.py` | Main entry point, hardware detection, config | `main()`, `detect_hardware()`, `TrainingConfig` |
| `training.py` | Training loop, validation, checkpointing | `Trainer`, `create_trainer()` |
| `data_handling.py` | Data loading, transforms, augmentation | `prepare_brats_data()`, `create_data_loaders()`, `get_base_transforms()` |
| `models.py` | Model creation, checkpoint loading | `create_model()`, `get_model_for_inference()` |
| `losses.py` | Loss functions | `CombinedLoss`, `create_loss_function()` |
| `metrics.py` | Metrics calculation | `MetricsCalculator`, `post_process_predictions()` |
| `logging_utils.py` | Early stopping, checkpointing | `EarlyStopping`, `save_checkpoint()`, `load_checkpoint()` |
| `inference.py` | Inference pipeline | `BraTSInference`, `run_inference_from_checkpoint()` |
| `run.sh` | Complete pipeline script | Shell script wrapper |

### API Code (`api/`)

| File | Purpose | Key Exports |
|------|---------|-------------|
| `main.py` | FastAPI server, REST endpoints | FastAPI app, endpoints |
| `dicom_converter.py` | NIfTI → DICOM conversion | `convert_patient_to_dicom()`, `nifti_to_dicom_series()`, `create_dicom_seg()` |
| `orthanc_client.py` | Orthanc PACS interface | `OrthancClient`, upload methods |
| `gcs_data_handler.py` | GCS data access and caching | `GCSDataHandler`, `list_patients()`, `download_patient()` |
| `static/index.html` | Patient selector UI | HTML/JS interface |

### Configuration (`pacs-bridge/`)

| File | Purpose |
|------|---------|
| `docker-compose.yml` | Container orchestration (Orthanc + OHIF) |
| `ohif-config.js` | OHIF viewer configuration |
| `orthanc.json` | Orthanc PACS configuration |

### Documentation

| File | Purpose |
|------|---------|
| `documentation.md` | This file - comprehensive documentation |
| `CODE_STRUCTURE.md` | Module structure and dependencies |
| `TRAINING_QUICK_START.md` | Quick start guide for training |
| `EARLY_STOPPING_GUIDE.md` | Early stopping implementation details |
| `INTEGRATION_SUMMARY.md` | DICOM viewer integration summary |
| `FIXES_APPLIED.md` | Bug fixes and solutions |
| `api/README.md` | API documentation |

### Data Directories

| Directory | Purpose |
|-----------|---------|
| `data/training_data1_v2/` | Primary training data |
| `data/training_data_additional/` | Additional training data |
| `data/validation_data/` | Validation/test data |
| `dicom_cache/` | Cached DICOM conversions (per patient) |

### Output Directories

| Directory | Purpose |
|-----------|---------|
| `code/checkpoints/{experiment}/` | Model checkpoints, training history |
| `code/outputs/{experiment}/inference_outputs/` | Inference predictions (NIfTI) |
| `code/outputs/{experiment}/terminal_log.txt` | Full training log |

---

## Conclusion

This documentation provides a comprehensive overview of the AI-MRI brain tumor segmentation pipeline. The system is designed for both research and clinical deployment, with automatic hardware optimization, robust error handling, and DICOM integration for clinical workflows.

For questions or issues, refer to:
- **Training Issues**: `TRAINING_QUICK_START.md`, `EARLY_STOPPING_GUIDE.md`
- **API Issues**: `api/README.md`
- **DICOM Issues**: `INTEGRATION_SUMMARY.md`, `FIXES_APPLIED.md`
- **Code Structure**: `CODE_STRUCTURE.md`

**Last Updated**: 2025-01-XX
**Version**: 1.0

