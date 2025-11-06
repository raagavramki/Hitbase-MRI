# BraTS Training - Quick Start Guide

## TL;DR - Just Run This

```bash
cd code
./run.sh my_experiment_name
```

That's it! Early stopping, smart checkpointing, and H100 optimization are all enabled by default.

---

## What Happens Automatically

✅ **Hardware auto-detected** (H100/A100/consumer GPU)
✅ **Early stopping enabled** (saves 70-90% compute cost)
✅ **Smart checkpointing** (best, last, periodic)
✅ **Pin memory disabled** (no crashes in containers)
✅ **CacheDataset disabled** (no "too many open files")
✅ **BF16 precision** (H100 native support)
✅ **Multi-worker DataLoader** (8 workers on H100)

---

## Expected Training Time & Cost

### H100 (80GB)
- **Without early stopping**: 24+ hours, ~$240
- **With early stopping**: 3-6 hours, ~$30-60
- **Savings**: ~$200 (85%)

### A100 (40GB)
- **Without early stopping**: 36+ hours, ~$180
- **With early stopping**: 5-8 hours, ~$25-40
- **Savings**: ~$150 (83%)

---

## Early Stopping Behavior

```
Epoch 1-20:   Rapid improvement → Training continues
Epoch 21-40:  Slower improvement → Training continues
Epoch 41-65:  No improvement → Patience counter increases
Epoch 66:     STOP! Best model was at epoch 40
```

**Result**:
- Trained for 66 epochs instead of 300
- Saved 234 epochs × 5 minutes = **19.5 hours**
- Saved **~$195** on H100

---

## Checkpoints Saved

1. **`best_model.pth`** ← **Use this for inference**
   - Highest validation Dice score
   - Updated automatically during training

2. **`last_model.pth`** ← Use to resume training
   - Most recent epoch
   - Contains early stopping state

3. **`epoch_XXX.pth`** ← Saved every 5 epochs
   - Track model evolution
   - Debug issues

---

## Advanced Usage

### Adjust Early Stopping

**Stop faster (save more money):**
```bash
# Edit train.py
config.early_stopping_patience = 15  # Default: 25
```

**Stop slower (better convergence):**
```bash
# Edit train.py
config.early_stopping_patience = 40  # Default: 25
```

**Disable early stopping:**
```bash
# Edit train.py
config.use_early_stopping = False
```

### Force Specific Hardware Profile

```bash
python train.py --profile h100    # Force H100 settings
python train.py --profile a100    # Force A100 settings
python train.py --profile auto    # Auto-detect (default)
```

### Resume Training

```bash
python train.py \
    --resume_from ./checkpoints/last_model.pth \
    --epochs 100
```

---

## Monitoring Training

### Watch for These Messages

✅ **Good signs:**
```
[EarlyStopping] Metric improved from 0.75 to 0.78 (+0.03). Resetting patience counter.
✓ Saved NEW BEST model (Dice: 0.7823)
```

⚠️ **Warning signs:**
```
[EarlyStopping] No improvement for 20/25 epochs. Best: 0.7823 at epoch 40
```
→ Training will stop in ~5 epochs

🛑 **Training stopped:**
```
Early stopping triggered at epoch 65
Best validation Dice: 0.7823 at epoch 40
```
→ Use `best_model.pth` for inference

---

## Troubleshooting

### Training crashes with "Pin memory thread exited"
**Fixed!** Pin memory is now auto-disabled for multi-worker scenarios.

### Training crashes with "Too many open files"
**Fixed!** CacheDataset is now disabled by default. `ulimit` is increased in run.sh.

### Training runs forever (approaching 300 epochs)
**Check:**
- Is early stopping enabled? (`config.use_early_stopping = True`)
- Is validation Dice improving every epoch? (unlikely after 100+ epochs)
- If truly improving, let it continue!

### Want to use the best model for inference

```bash
python inference.py \
    --checkpoint ./checkpoints/best_model.pth \
    --data_dir ../data/validation_data \
    --output_dir ./predictions
```

---

## Quick Configuration Reference

| Setting | Default | Description |
|---------|---------|-------------|
| `num_epochs` | 300 | Max epochs (early stopping usually stops earlier) |
| `early_stopping_patience` | 25 | Epochs to wait for improvement |
| `early_stopping_min_delta` | 0.001 | Minimum improvement (0.1% Dice) |
| `checkpoint_interval` | 5 | Save periodic checkpoint every N epochs |
| `batch_size` | 2 (H100) | Per-GPU batch size |
| `num_workers` | 8 (H100) | DataLoader workers |
| `cache_rate` | 0.0 | Disabled to avoid crashes |

---

## File Structure After Training

```
outputs/my_experiment_name/
├── checkpoints/
│   ├── best_model.pth          ← Use this!
│   ├── last_model.pth          ← Resume with this
│   ├── epoch_005.pth
│   ├── epoch_010.pth
│   ├── ...
│   └── training_history.csv    ← Metrics per epoch
├── inference_outputs/
│   └── (prediction masks if inference ran)
├── terminal_log.txt            ← Full training log
└── run_summary.txt             ← Summary report
```

---

## Cost Optimization Tips

1. **Use early stopping** (enabled by default)
   - Saves 70-90% of compute cost
   - No downside, only benefits

2. **Monitor training actively**
   - Check if Dice stopped improving
   - Can manually stop if plateau is clear

3. **Use spot instances** (if available)
   - RunPod/Lambda Labs offer spot pricing
   - ~50% cheaper than on-demand
   - Combine with early stopping for max savings

4. **Start with baseline config**
   - Don't overtrain on first run
   - Use early stopping to find convergence point
   - Adjust hyperparameters for second run

---

## Expected Results (BraTS 2024)

**Baseline SwinUNETR:**
- **Validation Dice**: 0.75-0.82 (varies by data split)
- **Training time**: 40-80 epochs with early stopping
- **Wall time**: 3-6 hours on H100
- **Cost**: $30-60 on RunPod H100

**What's considered good:**
- Dice > 0.75: Decent
- Dice > 0.80: Good
- Dice > 0.85: Excellent
- Dice > 0.90: State-of-the-art (rare)

---

## Next Steps After Training

1. **Check best model performance**
   ```bash
   # Look at training_history.csv
   # Find epoch with highest val_dice
   ```

2. **Run inference on test data**
   ```bash
   python inference.py --checkpoint ./checkpoints/best_model.pth
   ```

3. **Analyze results**
   - Check per-region Dice (WT/TC/ET)
   - Look for failure cases
   - Iterate on hyperparameters if needed

4. **Submit predictions** (if for competition)
   - Package inference outputs
   - Follow BraTS submission guidelines

---

**Ready to train? Just run:**
```bash
cd code && ./run.sh my_experiment
```

Training will start immediately with all optimizations enabled!
