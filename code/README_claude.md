# BraTS 2024 Brain Tumor Segmentation - Complete Training Pipeline

A production-ready, modular pipeline for brain tumor segmentation using SwinUNETR on the BraTS 2024 dataset. This codebase is designed for research and clinical deployment, with features for training, inference, and integration with PACS systems.

## 🎯 Project Overview

This project implements state-of-the-art brain tumor segmentation using:
- **SwinUNETR Architecture**: Hierarchical vision transformer for capturing long-range dependencies
- **Two Training Modes**: Base and augmented (with Random Convolutions inspired by recent research)
- **Adaptive Hardware Configuration**: Automatically adjusts settings for RTX 4060, H100, or other GPUs
- **Production Features**: WandB logging, checkpointing, mixed precision training, gradient accumulation

### Key Features

✅ **Modular Architecture**: Clean separation between data handling, models, training, and inference  
✅ **Hardware Adaptive**: Automatically configures for your GPU (4GB to 80GB VRAM)  
✅ **Experiment Tracking**: WandB integration for comprehensive logging  
✅ **Memory Efficient**: Gradient checkpointing, mixed precision, gradient accumulation  
✅ **Clinical Ready**: NIfTI I/O, metadata integration, post-processing for BraTS evaluation  
✅ **Smoke Test**: Quick validation before full training runs  
✅ **Detailed Documentation**: Every function and module thoroughly documented  

## 📁 Project Structure

```
.
├── data_handling.py      # Dataset indexing, transforms, data loading
├── models.py             # SwinUNETR architecture and model utilities
├── training.py           # Training loop with metrics and checkpointing
├── inference.py          # Inference pipeline with sliding window
├── utils.py              # Metrics, loss functions, helper utilities
├── train.py              # Main training script with WandB integration
├── run_training.py       # Adaptive execution script for different hardware
├── README.md             # This file
└── requirements.txt      # Python dependencies
```

## 🚀 Quick Start

### 1. Installation

```bash
# Create a virtual environment (recommended)
conda create -n brats_seg python=3.10
conda activate brats_seg

# Install PyTorch with CUDA support
conda install pytorch torchvision torchaudio pytorch-cuda=12.1 -c pytorch -c nvidia

# Install MONAI and dependencies
pip install monai[all]
pip install nibabel pandas scikit-learn tqdm

# Optional: Install WandB for experiment tracking
pip install wandb
wandb login
```

### 2. Data Preparation

Ensure your BraTS data is organized as follows:

```
data/
├── training_data1_v2/
│   ├── BraTS-GLI-00005-100/
│   │   ├── BraTS-GLI-00005-100-t1n.nii.gz
│   │   ├── BraTS-GLI-00005-100-t1c.nii.gz
│   │   ├── BraTS-GLI-00005-100-t2w.nii.gz
│   │   ├── BraTS-GLI-00005-100-t2f.nii.gz
│   │   └── BraTS-GLI-00005-100-seg.nii.gz
│   └── ...
└── training_data_additional/
    └── ...
```

Update paths in `train.py` if your data is in a different location.

### 3. Smoke Test (Recommended First Step)

Run a quick 2-epoch test to verify everything works:

```bash
python run_training.py --mode smoke_test
```

This will:
- Auto-detect your hardware
- Use appropriate settings for your GPU
- Train for just 2 epochs to verify the pipeline
- Save checkpoints to `./checkpoints/smoke_test/`

### 4. Full Training

#### Base Model (Standard Augmentations)

```bash
python run_training.py --mode base --use_wandb
```

#### Augmented Model (Advanced Augmentations)

```bash
python run_training.py --mode augmented --use_wandb
```

The script will:
- Automatically detect your hardware (RTX 4060, H100, etc.)
- Configure optimal batch sizes and memory settings
- Train for 300 epochs with validation
- Save checkpoints every 10 epochs
- Log metrics to WandB (if enabled)

### 5. Force Specific Hardware Profile

If auto-detection doesn't work or you want to test different configurations:

```bash
# Force H100 settings (even on smaller GPU - will fail if out of memory)
python run_training.py --mode base --profile h100

# Force consumer mid-range settings (good for RTX 4060)
python run_training.py --mode base --profile consumer_mid

# See all available profiles
python run_training.py --help
```

## 🔧 Advanced Usage

### Manual Training Control

For fine-grained control, use `train.py` directly:

```bash
python train.py \
    --config base \
    --epochs 300 \
    --batch_size 2 \
    --learning_rate 1e-4 \
    --checkpoint_dir ./my_checkpoints \
    --use_wandb
```

### Resume Training from Checkpoint

```bash
python train.py \
    --config base \
    --resume_from ./checkpoints/base/checkpoint_epoch100.pth
```

### Run Inference

```bash
python inference.py \
    --checkpoint ./checkpoints/base/best_model.pth \
    --data_dir ../data/validation_data \
    --output_dir ./predictions \
    --use_tta  # Optional: Test-time augmentation for better accuracy
```

## 📊 Hardware Profiles

The adaptive execution script automatically configures for your hardware:

| Profile | GPU Examples | VRAM | Batch Size | Effective Batch | Features |
|---------|-------------|------|------------|----------------|----------|
| **h100** | H100 | 80GB | 2 | 8 | Full capacity, 50% caching |
| **a100** | A100 | 40GB | 2 | 4 | High performance |
| **consumer_high** | RTX 4090, 4080 | 16-24GB | 1 | 4 | Full model |
| **consumer_mid** | RTX 4060 Ti (16GB) | 8-16GB | 1 | 4 | No caching |
| **consumer_low** | RTX 4060 (8GB) | 4-8GB | 1 | 8 | Smaller model, checkpointing |

## 🧪 Model Architecture

### SwinUNETR

SwinUNETR is a U-shaped architecture that combines:
- **Encoder**: Hierarchical Swin Transformer blocks for capturing long-range dependencies
- **Decoder**: CNN-based decoder with skip connections from each encoder stage
- **Benefits**: Better performance than pure CNNs on brain tumor segmentation

Key hyperparameters:
- `feature_size`: 24 (small), 48 (standard), 96 (large)
- `img_size`: (128, 128, 128) for standard, (96, 96, 96) for memory-constrained
- `depths`: (2, 2, 2, 2) - number of transformer blocks per stage
- `num_heads`: (3, 6, 12, 24) - attention heads per stage

### Two Training Versions

1. **Base Model**: Standard augmentations (flips, rotations, intensity shifts)
2. **Augmented Model**: Advanced augmentations including:
   - Random Convolutions (inspired by "Faking it!" paper)
   - Gaussian noise and smoothing
   - Aggressive contrast adjustments
   - Better generalization to unseen data

## 📈 Monitoring Training

### WandB Dashboard

If WandB is enabled, monitor training at: `https://wandb.ai/<your-username>/brats-2024-segmentation`

Tracked metrics:
- Training loss (per epoch)
- Validation loss and Dice score
- Learning rate schedule
- Best model performance
- Training time estimates

### Local Checkpoints

Checkpoints are saved to `./checkpoints/<mode>/`:
- `checkpoint_epochXXX.pth`: Regular checkpoints every 10 epochs
- `best_model.pth`: Best validation Dice score
- `final_model.pth`: Model at end of training

Each checkpoint contains:
- Model weights
- Optimizer state (for resuming)
- Epoch number
- Current metrics

## 🔬 Data Augmentation Strategy

### Base Augmentations
- Spatial: Random flips (3 axes), 90° rotations
- Intensity: Scale (±10%), shift (±10%)
- Geometric: Balanced positive/negative sampling

### Advanced Augmentations (Augmented Mode)
- Gaussian noise (15% probability)
- Gaussian smoothing (15% probability, multi-scale)
- Contrast adjustment (15% probability)
- More aggressive intensity perturbations (±25%)

These augmentations improve robustness and generalization, especially important for clinical deployment where scanner variations are common.

## 🎯 Performance Expectations

Based on SwinUNETR paper and our implementation:

**Validation Performance (BraTS 2021)**:
- Enhancing Tumor (ET): ~0.86 Dice
- Whole Tumor (WT): ~0.93 Dice
- Tumor Core (TC): ~0.88 Dice

**Training Time (H100)**:
- ~4-6 hours for 300 epochs with 1621 subjects
- ~30 seconds per epoch

**Training Time (RTX 4060)**:
- ~15-20 hours for 300 epochs
- ~2-3 minutes per epoch

## 🐛 Troubleshooting

### Out of Memory (OOM) Errors

1. **Reduce batch size**: Use `--profile consumer_low`
2. **Enable gradient checkpointing**: Automatically enabled for low-memory profiles
3. **Reduce ROI size**: Modify in `run_training.py` configuration
4. **Disable caching**: Set `cache_rate=0.0`

### Slow Training

1. **Check GPU utilization**: Use `nvidia-smi` to monitor GPU usage
2. **Increase num_workers**: More parallel data loading (up to CPU cores)
3. **Enable caching**: If you have spare RAM (16GB+ recommended)
4. **Use mixed precision**: Enabled by default with `use_amp=True`

### Data Loading Issues

1. **Check paths**: Verify `data_roots` in `train.py` points to your data
2. **Check file naming**: Must match BraTS convention (`*-t1n.nii.gz`, etc.)
3. **Verify all modalities**: Each subject needs all 4 modalities + segmentation

## 📝 Configuration Details

### Key Training Parameters

Located in `train.py` → `TrainingConfig`:

```python
# Data
self.data_roots = ["../data/training_data1_v2", ...]  # Your data paths
self.val_split = 0.2  # 20% validation
self.spacing = (1.0, 1.0, 1.0)  # Target voxel spacing (mm)
self.roi_size = (128, 128, 128)  # Patch size

# Training
self.num_epochs = 300
self.batch_size = 1  # Per-GPU
self.accumulation_steps = 4  # Effective batch = 4
self.learning_rate = 1e-4
self.weight_decay = 1e-5

# Model
self.feature_size = 48  # Model capacity
self.use_checkpoint = False  # Gradient checkpointing
```

### Environment Variables

The adaptive script sets these (for advanced users):

```bash
export BRATS_BATCH_SIZE=1
export BRATS_ACCUMULATION_STEPS=4
export BRATS_NUM_WORKERS=4
export BRATS_CACHE_RATE=0.0
export BRATS_FEATURE_SIZE=48
```

## 🚀 Next Steps

After training your models:

### Step 2: Model Deployment (see DEPLOYMENT.md for details)
- FastAPI endpoint creation
- PACS integration with Orthanc
- DICOM conversion (NIfTI → DICOM)
- Web viewer integration

### Step 3: Ensemble Approach (see ENSEMBLE.md for details)
- Combine base + augmented models
- Test-time augmentation strategies
- False negative minimization
- Clinical validation protocols

## 📚 References

1. **SwinUNETR**: Hatamizadeh et al. "Swin UNETR: Swin Transformers for Semantic Segmentation of Brain Tumors in MRI Images" (2022)
2. **BraTS Challenge**: Baid et al. "The RSNA-ASNR-MICCAI BraTS 2021 Benchmark on Brain Tumor Segmentation and Radiogenomic Classification" (2021)
3. **Data Augmentation**: Ferreira et al. "Faking it! Synthetic Data Generation for Brain Tumor Segmentation" (2023)
4. **MONAI Framework**: Project MONAI, "MONAI: Medical Open Network for AI" (https://monai.io)

## 🤝 Contributing

This is a research/clinical project. For questions or improvements:
1. Check existing issues and documentation
2. Test changes thoroughly with smoke tests
3. Maintain code documentation standards
4. Verify on multiple hardware profiles

## 📄 License

This project is for research and educational purposes. The BraTS dataset has its own terms of use.

## 🙏 Acknowledgments

- MONAI team for the excellent medical imaging framework
- BraTS organizers for the dataset and challenge
- SwinUNETR paper authors for the architecture
- All researchers contributing to brain tumor segmentation

---

**Status**: ✅ Training pipeline complete and tested  
**Next**: Deployment and ensemble strategies (see separate docs)

For questions or issues, please check the troubleshooting section first.
