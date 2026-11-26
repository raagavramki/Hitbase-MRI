# Model: SwinUNETR

`code/models.py` builds MONAI's `SwinUNETR` with the settings below. All values are from
`code/train.py` and the data_aug3 run log.

## Architecture

SwinUNETR (Hatamizadeh et al., 2022) pairs a 3D Swin Transformer encoder with a U-Net
style convolutional decoder.

```
Input (B, 4, 128, 128, 128)          t1n, t1c, t2w, t2f stacked as channels
  -> 3D patch embedding (2x2x2)       48 ch, 1/2 resolution
  -> Swin stage 1                     96 ch, 1/4
  -> Swin stage 2                     192 ch, 1/8
  -> Swin stage 3                     384 ch, 1/16
  -> Swin stage 4                     768 ch, 1/32 (bottleneck)
  -> decoder: upsample + skip connection + residual conv block at each scale
  -> 1x1x1 conv                       (B, 5, 128, 128, 128): background + 4 labels
```

- **Shifted-window self-attention** (window 7) mixes context within local 3D windows and,
  by shifting the windows between blocks, across them, at a cost that grows linearly with
  volume size rather than quadratically.
- **Hierarchical features**: early stages capture texture and edges, deeper stages capture
  tumour extent and how the sub-regions relate to each other.
- **Skip connections** carry full-resolution encoder features to the decoder, which keeps
  thin structures such as the enhancing rim.
- **Multi-modal input**: each sequence shows different tissue. Contrast T1 shows
  enhancement (ET), FLAIR shows oedema (SNFH), T2 shows fluid in the resection cavity
  (RC). The first layer learns how to combine them.

Parameters: 62,192,039 (`feature_size=48`). Dropout and stochastic depth are off;
gradient checkpointing is off (`use_checkpoint=False`).

## Why SwinUNETR

- Strong BraTS 2021 results with a public MONAI recipe to build on.
- Long-range context helps with large, multi-focal post-treatment tumours.
- Native 3D processing, without the slice-wise artefacts of 2D models.

## Training configuration (data_aug3)

| Setting | Value | Reason |
|---|---|---|
| Spacing | 1 mm isotropic | BraTS native resolution |
| ROI | 128^3 random crop | Fits most tumours with context; fits memory at batch 2 |
| Batch | 2 x 4 accumulation = 8 effective | 3D volumes limit batch size; accumulation stabilises gradients |
| Optimiser | AdamW, lr 1e-4, weight decay 1e-5 | Standard for transformer segmentation |
| Schedule | 10 warm-up epochs, then cosine decay | Avoids early instability in attention layers |
| Loss | Dice + cross-entropy, 0.5 / 0.5 | Dice optimises overlap; CE gives stable gradients |
| Augmentation | Flips, 90-degree rotations, intensity scale/shift, Gaussian noise, smoothing, contrast | Regularisation; the main change from base_run2 |
| Early stopping | patience 25 on val Dice | Stopped at epoch 99 of 250 |
| Inference | sliding window, overlap 0.5 | Covers the whole volume with overlapping 128^3 tiles |

## Feature size and memory

| `feature_size` | Use |
|---|---|
| 24 | Consumer GPUs (~8 GB), lower accuracy |
| 48 | Used here: balanced; trained on a single H100 80 GB |
| 96 | Higher capacity, roughly 4x the activation memory |
