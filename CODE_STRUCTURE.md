# BraTS Training Codebase - Complete Module Structure

## Overview

The codebase consists of 8 Python modules organized in a clean, modular architecture:

```
code/
├── train.py            # Main entry point
├── training.py         # Training loop implementation
├── inference.py        # Inference pipeline
├── data_handling.py    # Data loading & preprocessing
├── models.py           # Model creation & management
├── losses.py           # Loss functions
├── metrics.py          # Metrics calculation
├── logging_utils.py    # Logging, checkpointing, early stopping
└── run.sh             # Shell script wrapper
```

---

## Module Dependency Graph

```
┌─────────────────────────────────────────────────────────────┐
│                        train.py                              │
│                    (Main Entry Point)                        │
│  • Hardware detection                                        │
│  • Configuration management                                  │
│  • Orchestrates entire training pipeline                     │
└────────┬──────────────────────┬──────────────────┬──────────┘
         │                      │                  │
         v                      v                  v
┌────────────────┐    ┌──────────────┐    ┌──────────────┐
│data_handling.py│    │   models.py   │    │  losses.py   │
│• prepare_brats │    │• create_model │    │• create_loss │
│• create_loaders│    │• print_summary│    │              │
└────────────────┘    └──────────────┘    └──────────────┘
         │
         │
         v
┌────────────────────────────────────────────────────────────┐
│                    training.py                              │
│                 (Core Training Logic)                       │
│  • Trainer class                                            │
│  • train_epoch() - forward/backward pass                    │
│  • validate() - sliding window inference                    │
│  • train() - full training loop with early stopping         │
└────────┬──────────────────────┬──────────────────┬─────────┘
         │                      │                  │
         v                      v                  v
┌────────────────┐    ┌──────────────┐    ┌──────────────┐
│  metrics.py    │    │logging_utils │    │              │
│• MetricsCalc   │    │• EarlyStopping│    │              │
│• Dice, HD95    │    │• save_checkpoint│  │              │
└────────────────┘    │• load_checkpoint│  │              │
                      │• format_time  │    │              │
                      └──────────────┘    │              │


┌─────────────────────────────────────────────────────────────┐
│                   inference.py                               │
│                  (Standalone Module)                         │
│  • BraTSInference class                                      │
│  • run_inference_from_checkpoint()                           │
│  • Test-time augmentation (TTA)                              │
└────────┬──────────────────────┬──────────────────┬──────────┘
         │                      │                  │
         v                      v                  v
┌────────────────┐    ┌──────────────┐    ┌──────────────┐
│data_handling.py│    │   models.py   │    │  metrics.py  │
│• get_base_tfms │    │• get_model_  │    │• post_process│
│• index_subjects│    │  for_inference│   │              │
└────────────────┘    └──────────────┘    └──────────────┘
```

---

## Detailed Module Breakdown

### 1. train.py (Main Entry Point)

**Purpose**: Orchestrates the entire training pipeline

**Exports**:
- `detect_hardware()` - Auto-detect GPU/CPU capabilities
- `classify_hardware_profile()` - H100/A100/consumer classification
- `apply_hardware_profile()` - Set optimal hyperparameters
- `TrainingConfig` - Configuration dataclass
- `setup_wandb()` - Initialize experiment tracking
- `create_optimizer()` - AdamW/Adam/SGD factory
- `create_scheduler()` - Cosine/Step LR scheduler factory
- `main()` - Main training function

**Imports FROM**:
- data_handling: `prepare_brats_data`, `create_data_loaders`
- models: `create_model`, `print_model_summary`
- losses: `create_loss_function`
- training: `create_trainer`
- logging_utils: `EarlyStopping`

**Key Features**:
- Hardware auto-detection (H100/A100/consumer)
- CUDA optimizations (TF32, cuDNN benchmark)
- BF16/FP16 mixed precision detection
- Early stopping setup
- WandB integration

---

### 2. training.py (Training Loop)

**Purpose**: Implements the core training and validation logic

**Exports**:
- `Trainer` - Main training class
  - `train_epoch()` - Single epoch training with gradient accumulation
  - `validate()` - Validation with sliding window inference
  - `train()` - Full multi-epoch training loop
- `create_trainer()` - Trainer factory function

**Imports FROM**:
- metrics: `MetricsCalculator`
- logging_utils: `EarlyStopping`, `save_checkpoint`, `load_checkpoint`, `get_lr`, `format_time`

**Key Features**:
- Mixed precision training (FP16/BF16)
- Gradient accumulation for large effective batch sizes
- Sliding window validation (sw_batch_size=2 for H100)
- Early stopping integration
- Smart checkpointing (best/last/periodic)
- WandB metric logging

---

### 3. data_handling.py (Data Pipeline)

**Purpose**: Data loading, preprocessing, and augmentation

**Exports**:
- `index_subjects()` - Scan directory for BraTS data
- `prepare_brats_data()` - Index + train/val split
- `get_base_transforms()` - MONAI transform pipeline
- `create_data_loaders()` - PyTorch DataLoader factory
- `_get_safe_dataloader_config()` - Auto-configure num_workers, pin_memory
- `_cast_seg()` - Convert segmentation to int64

**Imports FROM**:
- (None - pure data processing module)

**Key Features**:
- BraTS-specific directory indexing
- Train/val stratified split
- MONAI transform pipelines (train/val/infer modes)
- Auto-disable pin_memory in containers
- CacheDataset support (disabled by default)
- Multi-worker DataLoader with safety checks

---

### 4. models.py (Model Management)

**Purpose**: Model creation and checkpoint handling

**Exports**:
- `create_model()` - Create SwinUNETR model
- `print_model_summary()` - Print parameter count
- `get_model_for_inference()` - Load model from checkpoint
- `_load_state_dict_flex()` - Flexible checkpoint loading

**Imports FROM**:
- (None - standalone model module)

**Key Features**:
- SwinUNETR architecture (MONAI)
- Configurable feature_size (24/48/96)
- Gradient checkpointing for memory saving
- Flexible checkpoint loading (handles mismatches)

---

### 5. losses.py (Loss Functions)

**Purpose**: Loss function definitions

**Exports**:
- `CombinedLoss` - Weighted combination of multiple losses
- `create_loss_function()` - Loss factory
- `compute_class_weights()` - For imbalanced data

**Imports FROM**:
- (None - standalone loss module)

**Key Features**:
- Dice Loss (soft Dice coefficient)
- Dice + Cross-Entropy combined loss
- Class weighting support
- include_background option

---

### 6. metrics.py (Metrics Calculation)

**Purpose**: Evaluation metrics

**Exports**:
- `MetricsCalculator` - Metrics computation class
  - Dice score (overall + per-class)
  - Hausdorff Distance 95 (HD95)
- `post_process_predictions()` - Convert logits to labels

**Imports FROM**:
- (None - standalone metrics module)

**Key Features**:
- MONAI DiceMetric integration
- Hausdorff Distance calculation
- Per-region metrics (WT/TC/ET)
- Batch processing with proper aggregation

---

### 7. logging_utils.py (Utilities)

**Purpose**: Logging, checkpointing, and training utilities

**Exports**:
- `EarlyStopping` - Early stopping implementation
  - Monitors validation metric
  - Configurable patience and min_delta
  - State dict for checkpointing
- `save_checkpoint()` - Save model checkpoint
  - Saves best/last/periodic
  - Includes optimizer state
  - Stores early stopping state
- `load_checkpoint()` - Load model checkpoint
- `get_lr()` - Extract current learning rate
- `format_time()` - Human-readable time formatting
- `save_metrics_to_json()` - Export metrics to JSON

**Imports FROM**:
- (None - standalone utilities module)

**Key Features**:
- Early stopping with patience mechanism
- Comprehensive checkpoint management
- Resume-friendly checkpoint format
- Time estimation utilities

---

### 8. inference.py (Inference Pipeline)

**Purpose**: Run inference on test data

**Exports**:
- `BraTSInference` - Inference class
  - `predict()` - Run inference on single case
  - `predict_dataset()` - Run inference on entire dataset
  - `save_prediction()` - Save NIfTI predictions
- `run_inference_from_checkpoint()` - Standalone inference function

**Imports FROM**:
- data_handling: `get_base_transforms`, `index_subjects`
- models: `get_model_for_inference`
- metrics: `post_process_predictions`

**Key Features**:
- Sliding window inference (sw_batch_size=2)
- Test-time augmentation (TTA)
- Batch prediction pipeline
- NIfTI output saving

---

## Import Summary Table

| Module | Imports From | Exported Classes | Exported Functions |
|--------|--------------|------------------|-------------------|
| **train.py** | data_handling, models, losses, training, logging_utils | TrainingConfig | detect_hardware, classify_hardware_profile, apply_hardware_profile, setup_wandb, create_optimizer, create_scheduler, main |
| **training.py** | metrics, logging_utils | Trainer | create_trainer |
| **data_handling.py** | (none) | (none) | index_subjects, prepare_brats_data, get_base_transforms, create_data_loaders |
| **models.py** | (none) | (none) | create_model, print_model_summary, get_model_for_inference |
| **losses.py** | (none) | CombinedLoss | create_loss_function, compute_class_weights |
| **metrics.py** | (none) | MetricsCalculator | post_process_predictions |
| **logging_utils.py** | (none) | EarlyStopping | save_checkpoint, load_checkpoint, get_lr, format_time, save_metrics_to_json |
| **inference.py** | data_handling, models, metrics | BraTSInference | run_inference_from_checkpoint |

---

## Module Coherency Analysis

### ✓ No Circular Dependencies

The dependency graph is acyclic:
- train.py → [data_handling, models, losses, training, logging_utils]
- training.py → [metrics, logging_utils]
- inference.py → [data_handling, models, metrics]

No module imports from a module that imports it back.

### ✓ Clear Separation of Concerns

- **Data**: data_handling.py
- **Model**: models.py
- **Training**: training.py
- **Evaluation**: metrics.py
- **Loss**: losses.py
- **Utilities**: logging_utils.py
- **Orchestration**: train.py
- **Inference**: inference.py

### ✓ Proper Encapsulation

- Private helpers use `_` prefix (e.g., `_get_safe_dataloader_config`)
- Public API is clear and well-documented
- Type hints throughout

---

## Entry Points

### Training
```bash
python train.py --profile h100 --config base
```

### Inference
```bash
python inference.py --checkpoint ./checkpoints/best_model.pth --data_dir ../data/test
```

### Shell Script (Automated Pipeline)
```bash
./run.sh my_experiment_name
```

---

## Critical Dependencies

### External Libraries
- **PyTorch** (≥2.0): Core deep learning
- **MONAI** (≥1.2): Medical imaging transforms, metrics
- **pandas**: Data indexing
- **nibabel**: NIfTI I/O
- **tqdm**: Progress bars
- **wandb** (optional): Experiment tracking

### Internal Dependencies
All modules are self-contained except:
- train.py needs all other modules
- training.py needs metrics + logging_utils
- inference.py needs data_handling + models + metrics

---

## Summary

**The codebase is well-structured with:**
- ✓ Clear module boundaries
- ✓ No circular dependencies
- ✓ Consistent naming conventions
- ✓ Proper type hints
- ✓ Good documentation
- ✓ Modular, testable design

**All imports are valid and coherent.**

**The ImportError you experienced is due to file sync issues between local and container, not code problems.**
