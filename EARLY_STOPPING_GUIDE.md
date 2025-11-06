# Early Stopping & Smart Checkpointing - Implementation Guide

## Problem Solved

**Original issue**: Training for 300 epochs on H100 would cost **~$200-300** and take **24+ hours**, with most epochs not improving the model (wasted compute).

**Solution**: Intelligent early stopping that automatically detects when the model stops improving and halts training, saving significant time and money.

---

## What Was Added

### 1. **Early Stopping Class** ([logging_utils.py:21-138](code/logging_utils.py#L21-L138))

Monitors validation Dice score and stops training when improvement plateaus.

**Key Features:**
- **Patience**: 25 epochs - waits for improvement before stopping
- **Min Delta**: 0.001 (0.1% Dice improvement) - minimum improvement to count
- **Mode**: 'max' for Dice (higher is better)
- **Verbose**: Prints clear messages about progress

**How it works:**
```python
early_stopping = EarlyStopping(patience=25, min_delta=0.001, mode='max')

for epoch in range(num_epochs):
    val_dice = validate(...)

    if early_stopping(val_dice, epoch):
        print("Training stopped early!")
        break  # Exit training loop
```

### 2. **Enhanced Checkpointing** ([logging_utils.py:178-246](code/logging_utils.py#L178-L246))

Now saves **three types** of checkpoints:

1. **`best_model.pth`** - Best validation Dice score (for inference)
2. **`last_model.pth`** - Most recent epoch (for resuming training)
3. **`epoch_XXX.pth`** - Periodic snapshots every 5 epochs

**Benefits:**
- Never lose your best model
- Can resume from any point
- Track model evolution over time

### 3. **Integration into Training Loop** ([training.py:306-402](code/training.py#L306-L402))

The training loop now:
- Checks early stopping after each validation
- Saves comprehensive checkpoints with early stopping state
- Breaks early if patience is exhausted
- Prints clear messages about why training stopped

### 4. **Configuration** ([train.py:264-271](code/train.py#L264-L271))

Added to `TrainingConfig`:
```python
self.use_early_stopping = True
self.early_stopping_patience = 25  # epochs
self.early_stopping_min_delta = 0.001  # 0.1% Dice
self.checkpoint_interval = 5  # Save every 5 epochs
```

---

## Expected Behavior

### Example Training Run

```
Epoch 1/300
  Train Loss: 1.3931
  Val Loss: 1.4374
  Val Dice: 0.0194
  [EarlyStopping] Initial best score: 0.0194
  ✓ Saved NEW BEST model (Dice: 0.0194)

Epoch 5/300
  Train Loss: 0.8234
  Val Loss: 0.7891
  Val Dice: 0.4521
  [EarlyStopping] Metric improved from 0.0194 to 0.4521 (+0.4327). Resetting patience counter.
  ✓ Saved NEW BEST model (Dice: 0.4521)
  Saved periodic checkpoint: epoch_005.pth

Epoch 20/300
  Train Loss: 0.3421
  Val Loss: 0.3198
  Val Dice: 0.7823
  [EarlyStopping] Metric improved from 0.7654 to 0.7823 (+0.0169). Resetting patience counter.
  ✓ Saved NEW BEST model (Dice: 0.7823)

Epoch 35/300
  Train Loss: 0.2891
  Val Loss: 0.3205
  Val Dice: 0.7819
  [EarlyStopping] No improvement for 15/25 epochs. Best: 0.7823 at epoch 20

Epoch 45/300
  Train Loss: 0.2654
  Val Loss: 0.3287
  Val Dice: 0.7801
  [EarlyStopping] No improvement for 25/25 epochs. Best: 0.7823 at epoch 20

============================================================
Early stopping triggered at epoch 45
Best validation Dice: 0.7823 at epoch 20
============================================================

✓ Training completed!
Total time: 3h 42m
```

### What Just Happened?

Instead of running all 300 epochs (24+ hours), training stopped at epoch 45 (3.7 hours) because:
1. Best Dice was 0.7823 at epoch 20
2. No improvement for 25 consecutive epochs
3. Early stopping saved **~20 hours** of compute time!

---

## Cost Savings on H100

| Scenario | Epochs | Time | Cost (RunPod H100) | Savings |
|----------|--------|------|-------------------|---------|
| **Without early stopping** | 300 | 24h | ~$240 (@$10/hr) | - |
| **With early stopping (typical)** | 40-80 | 3-6h | ~$30-60 | **$180-210** (75-85%) |
| **With early stopping (best case)** | 25-40 | 2-3h | ~$20-30 | **$210-220** (90%) |

**Typical behavior:**
- Model improves rapidly in first 20-40 epochs
- Improvements slow down significantly after
- Early stopping catches the plateau and stops
- Saves 70-90% of compute cost

---

## Checkpointing Strategy

### Files Saved

1. **`best_model.pth`** ← Use this for inference
   - Contains model at peak validation Dice
   - Automatically updated when new best is found
   - Includes all state for reproducibility

2. **`last_model.pth`** ← Use this to resume training
   - Most recent epoch
   - Updated every epoch
   - Contains early stopping state for seamless resuming

3. **`epoch_XXX.pth`** ← Periodic snapshots
   - Saved every 5 epochs (configurable)
   - Track model evolution
   - Debug overfitting issues

### Example Checkpoint Directory

```
checkpoints/
├── best_model.pth          # Epoch 20, Dice: 0.7823
├── last_model.pth          # Epoch 45, Dice: 0.7801
├── epoch_005.pth          # Epoch 5,  Dice: 0.4521
├── epoch_010.pth          # Epoch 10, Dice: 0.6234
├── epoch_015.pth          # Epoch 15, Dice: 0.7321
├── epoch_020.pth          # Epoch 20, Dice: 0.7823 ← Same as best
├── epoch_025.pth          # Epoch 25, Dice: 0.7815
├── epoch_030.pth          # Epoch 30, Dice: 0.7809
├── epoch_035.pth          # Epoch 35, Dice: 0.7819
├── epoch_040.pth          # Epoch 40, Dice: 0.7802
├── epoch_045.pth          # Epoch 45, Dice: 0.7801 ← Same as last
└── training_history.csv   # Full metrics log
```

---

## Overfitting Detection

Early stopping helps catch overfitting automatically. Watch for these patterns:

### Healthy Training (Early Stopping Working Well)
```
Epoch 10: Train Loss 0.4  Val Loss 0.42  Val Dice 0.65
Epoch 20: Train Loss 0.3  Val Loss 0.32  Val Dice 0.78  ← Best
Epoch 30: Train Loss 0.25 Val Loss 0.33  Val Dice 0.78  ← Plateau
Epoch 40: Train Loss 0.22 Val Loss 0.34  Val Dice 0.77  ← Early stop
```
✅ **Result**: Stopped at epoch 40, saved 260 epochs of compute

### Overfitting Detected
```
Epoch 10: Train Loss 0.4  Val Loss 0.42  Val Dice 0.65
Epoch 20: Train Loss 0.3  Val Loss 0.32  Val Dice 0.78  ← Best
Epoch 30: Train Loss 0.2  Val Loss 0.35  Val Dice 0.76  ← Diverging!
Epoch 40: Train Loss 0.15 Val Loss 0.38  Val Dice 0.74  ← Worse
```
⚠️ **Warning**: Train loss decreasing but val loss increasing = overfitting
✅ **Action**: Early stopping will trigger, use best_model.pth from epoch 20

---

## Configuration Options

### Adjusting Early Stopping Behavior

**More aggressive (faster stopping, less compute):**
```python
config.early_stopping_patience = 15  # Default: 25
config.early_stopping_min_delta = 0.002  # Default: 0.001
```
- Stops after 15 epochs without 0.2% improvement
- Best for: Quick experimentation, limited budget

**More patient (longer training, better convergence):**
```python
config.early_stopping_patience = 40  # Default: 25
config.early_stopping_min_delta = 0.0005  # Default: 0.001
```
- Waits 40 epochs for 0.05% improvement
- Best for: Final model training, ample budget

**Disable early stopping:**
```python
config.use_early_stopping = False
```
- Runs full 300 epochs (not recommended for H100)

### Adjusting Checkpoint Frequency

**More frequent (better granularity, more disk space):**
```python
config.checkpoint_interval = 2  # Default: 5
```
- Saves every 2 epochs
- Disk usage: ~200GB for 100 epochs (each checkpoint ~2GB)

**Less frequent (less disk space, coarser granularity):**
```python
config.checkpoint_interval = 10  # Default: 5
```
- Saves every 10 epochs
- Disk usage: ~100GB for 100 epochs

---

## Resuming Training

If training is interrupted or you want to continue past early stopping:

```bash
python train.py \
    --config base \
    --profile h100 \
    --resume_from ./checkpoints/last_model.pth \
    --epochs 100  # Continue for more epochs
```

The early stopping state is saved in the checkpoint, so it will resume with the same patience counter.

---

## Monitoring Training

### Key Metrics to Watch

1. **Val Dice** - Primary metric, higher is better
2. **Train Loss vs Val Loss** - Should track together
3. **Early Stopping Counter** - How close to stopping
4. **Best Epoch** - When was the best model found

### Red Flags

⚠️ **Train Dice increasing, Val Dice flat/decreasing for >15 epochs**
- Overfitting detected
- Early stopping will trigger soon
- Best model is from earlier epoch

⚠️ **Both Train and Val Dice stuck for >20 epochs**
- Learning rate might be too low
- Model might have converged
- Early stopping will trigger

⚠️ **Val Loss increasing while Train Loss decreasing**
- Classic overfitting
- Early stopping will save you from wasting compute

---

## Summary

✅ **Early stopping enabled by default**
- Patience: 25 epochs
- Min delta: 0.001 (0.1% Dice)
- Saves 70-90% of compute cost

✅ **Smart checkpointing**
- Best model saved automatically
- Last model for resuming
- Periodic snapshots every 5 epochs

✅ **H100 optimized**
- Typical training: 40-80 epochs instead of 300
- Cost: $30-60 instead of $240
- Time: 3-6 hours instead of 24 hours

✅ **Automatic overfitting prevention**
- Monitors validation metrics
- Stops when improvement plateaus
- Uses best model, not last model

**Your next training run will automatically benefit from all these improvements!**
