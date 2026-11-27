# Model: SwinUNETR

`code/models.py` builds MONAI's `SwinUNETR` with the settings below. The values are from
`code/models.py`, `code/train.py`, `code/losses.py`, `code/data_handling.py` and the
configuration printed at the top of the data_aug3 terminal log.

One architecture was trained, from scratch, without pretrained weights. Research
prototype: the model is not validated for clinical decision-making.

## Architecture

SwinUNETR (Hatamizadeh et al., 2022) pairs a 3D Swin Transformer encoder with a U-Net
style convolutional decoder. Channel counts and resolutions for `feature_size=48`:

```
Input (B, 4, 128, 128, 128)          t1n, t1c, t2w, t2f stacked as channels
  -> 3D patch embedding (2x2x2)       48 ch, 1/2 resolution
  -> Swin stage 1 + patch merging     96 ch, 1/4
  -> Swin stage 2 + patch merging     192 ch, 1/8
  -> Swin stage 3 + patch merging     384 ch, 1/16
  -> Swin stage 4 + patch merging     768 ch, 1/32 (bottleneck)
  -> decoder: upsample + skip connection + residual conv block at each scale
  -> 1x1x1 conv                       (B, 5, 128, 128, 128): background + 4 labels
```

- MONAI defaults are used for everything `models.py` does not set: two Swin blocks per
  stage, 3 / 6 / 12 / 24 attention heads, window size 7, instance normalisation.
- **Shifted-window self-attention** mixes context within local 3D windows and, by shifting
  the windows between blocks, across them, at a cost that grows linearly with volume size
  rather than quadratically.
- **Skip connections** carry encoder features at each resolution to the decoder.
- **Multi-modal input**: the four sequences are stacked as input channels and combined
  from the first layer on.

Parameters: 62,192,039 (`feature_size=48`, 4 input channels, 5 output classes). Dropout
and stochastic depth are off; gradient checkpointing is off (`use_checkpoint=False`).

## Why SwinUNETR

- A public MONAI implementation and BraTS 2021 recipe to build on (`models.py` follows
  the constructor call of MONAI's `swin_unetr_brats21_segmentation_3d` tutorial).
- Native 3D processing with long-range context, which was expected to suit large and
  multi-focal post-treatment tumours.

These were the reasons for the choice. They were not tested here: no other architecture
and no baseline such as nnU-Net was trained on the same split.

## Training configuration (data_aug3)

| Setting | Value | Note |
|---|---|---|
| Orientation, spacing | RAS, 1 mm isotropic | linear interpolation for images, nearest for labels |
| Normalisation | z-score per modality over non-zero voxels | `NormalizeIntensityd(nonzero=True, channel_wise=True)` |
| ROI | one 128^3 crop per scan and epoch | uniformly random position, not centred on the tumour |
| Batch | 2 x 4 accumulation steps = 8 effective | 3D volumes limit the batch size |
| Optimiser | AdamW, lr 1e-4, weight decay 1e-5 | gradient clipping at norm 1.0 |
| Precision | mixed precision, bfloat16 | selected automatically on the H100 |
| Schedule | linear warm-up over 10 epochs, then cosine decay over the 250-epoch budget | stepped once per epoch; the first epoch runs at learning rate 0 |
| Loss | MONAI `DiceCELoss`, 0.5 Dice + 0.5 cross-entropy | background excluded from the Dice term only; squared predictions in the Dice denominator |
| Augmentation | flips on three axes, 90-degree rotations, intensity scale and shift (p=0.5 each); Gaussian noise (p=0.2), Gaussian smoothing (p=0.2), contrast adjustment (p=0.3, gamma 0.7-1.5) | the last three were added for data_aug3 |
| Early stopping | patience 25 on validation Dice, min delta 1e-4 | stopped at epoch 99 of 250 |
| Validation | one random 128^3 crop per scan, single forward pass | see `docs/results/RESULTS.md` for the metric |
| Inference | sliding window 128^3, overlap 0.5, over the whole volume | optional flip test-time augmentation |

The hyperparameters were chosen by manual experimentation, not by a systematic search.
base_run2 differed from data_aug3 in augmentation, ROI size (96^3) and early-stopping
min delta (1e-3); see `HISTORY.md`.

## Feature size

Only `feature_size=48` was trained (both recorded runs, on a single NVIDIA H100 80 GB).
The `consumer_low` and `cpu` hardware profiles in `train.py` set `feature_size=24` to
reduce memory use; no run with that setting is recorded, so its accuracy is unknown.
