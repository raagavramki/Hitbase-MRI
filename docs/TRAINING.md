# Training and Inference

How the training and inference code in `code/` works and how to run it. The recorded
runs, their numbers and the caveats on how validation Dice was measured are in
[HISTORY.md](HISTORY.md); remaining limitations are in [LIMITATIONS.md](LIMITATIONS.md).

Research prototype: models and masks produced with this code are not validated for
clinical decision-making.

## Code layout (`code/`)

| File | Role |
|---|---|
| `train.py` | Entry point: configuration (`TrainingConfig`), hardware profiles, GCS/Vertex flags |
| `training.py` | `Trainer`: epoch loop, validation, HD95, checkpoints |
| `data_handling.py` | Scan indexing, MONAI transforms, train/val split, data loaders |
| `models.py` | SwinUNETR factory, model summary, checkpoint loading |
| `losses.py` | Dice + cross-entropy loss |
| `metrics.py` | Dice / HD95 via MONAI (`MetricsCalculator`), post-processing rule |
| `logging_utils.py` | Checkpoint save/load, `EarlyStopping` |
| `inference.py` | Full-volume prediction on new scans, NIfTI output, optional Dice |
| `run.sh` | Train + infer + summarise one experiment into `outputs/<name>/` |
| `gcs_handle.py`, `vertex_ai_utils.py` | Optional GCP support (see `GCP_DEPLOYMENT.md`) |

Notebooks (not part of the pipeline; outputs stripped): `data.ipynb` (data exploration),
`seg_overlay.ipynb` (overlay plots), `unet-smoke.ipynb` (early 3D U-Net smoke test).

## Data layout

```
data/
  training_data1_v2/BraTS-GLI-00005-100/BraTS-GLI-00005-100-{t1n,t1c,t2w,t2f,seg}.nii.gz
  training_data_additional/...
  validation_data/...            # official validation set, no -seg files
```

BraTS 2024 GLI labels: `0 background, 1 NETC, 2 SNFH, 3 ET, 4 RC`.
The data is downloaded from Synapse under the BraTS data use agreement and is not
redistributed in this repository. Neither are the trained weights, so the commands below
train a new model; they do not reproduce the recorded checkpoints bit for bit.

## Environment

```bash
conda env create -f environment.yml    # Python 3.12; training, API and tools packages
conda activate hitbase
```

pip installs the default PyTorch build that MONAI pulls in. For a specific CUDA build,
install PyTorch into the environment first, then run
`pip install -r code/requirements.txt`.

`code/requirements.txt` gives version bounds, not exact pins: MONAI 1.5 or newer (which
needs torch 2.4.1 or newer; `models.py` uses the MONAI 1.5 `SwinUNETR` signature) and
`einops`, which MONAI's SwinUNETR needs at the first forward pass. The header of that
file lists the versions the release checks were run with (Python 3.12.15, torch 2.14.1,
MONAI 1.6.1). The package versions of the 2025 training environment were not recorded;
the logs show Python 3.12 only. A fresh install may therefore resolve newer versions
than either.

Weights & Biases is optional. Without the `wandb` package, or with `--no_wandb`, training
logs locally only; `WANDB_MODE=offline` and `WANDB_MODE=disabled` are honoured by wandb
itself. Both recorded runs had wandb disabled.

## Train

```bash
cd code
./run.sh my_experiment        # train.py --config aug --profile auto --epochs 250, then inference
```

`run.sh` writes everything under `code/outputs/my_experiment/`, stops if training fails,
then runs `inference.py` with test-time augmentation on `data/validation_data` using
`checkpoints/best_model.pth` of that run.

Or directly:

```bash
python train.py --config aug --profile auto
python train.py --config aug --profile consumer_mid --epochs 100 --no_wandb
```

Command-line options are `--config`, `--profile`, `--epochs`, `--batch_size`,
`--learning_rate`, `--checkpoint_dir`, `--resume_from`, `--use_wandb`, `--no_wandb` and the
GCP flags. Everything else (ROI, augmentation, early stopping, HD95 interval) is set in
`TrainingConfig` in `train.py`.

Hardware profiles (`--profile`): `h100`, `a100`, `consumer_high`, `consumer_mid`,
`consumer_low`, `cpu`, or `auto`. On H100 the batch size is 2 with 4 accumulation steps
(effective 8); consumer profiles use batch size 1. `consumer_low` and `cpu` also reduce
`feature_size` to 24; no run with those profiles is recorded.

### What a training run does

- Split: all labelled scans under the two training folders are split at random per scan,
  80/20 with seed 42 (1,296 / 325 for the local data). The split is not grouped by
  patient. Only the split is seeded; weight initialisation, augmentation and crops are
  not, so two runs of the same configuration will differ.
- Preprocessing: reorientation to RAS, resampling to 1 mm, z-score normalisation per
  modality over non-zero voxels, one uniformly random ROI crop per scan and epoch.
- Loss: MONAI `DiceCELoss`, weights 0.5 / 0.5. The background channel is excluded from the
  Dice term only; cross-entropy covers all five classes.
- Optimisation: AdamW (lr 1e-4, weight decay 1e-5), mixed precision, gradient clipping
  1.0. The schedule is stepped once per epoch: linear warm-up over 10 epochs starting at
  zero, so the first epoch runs with learning rate 0, then cosine decay over the epoch
  budget.
- Validation, every epoch: one random crop of the training ROI size per validation scan,
  through sliding-window inference. `Trainer.validate` is always called with its defaults
  (128-cubed window, overlap 0.5). The `val_roi_size` and `val_overlap` fields of
  `TrainingConfig` are defined but never read. Dice is averaged per scan over the labels
  present in the crop's reference mask and then over scans; the exact definition is in
  `docs/results/RESULTS.md`.
- HD95, every 15 epochs on the crops of the first 8 validation scans. The value is a mean
  of cumulative means (see `RESULTS.md`) and is a rough trend indicator only.
- Early stopping on validation Dice (patience 25, min delta 1e-4).

### Presets and the two recorded runs

The defaults in `TrainingConfig` changed between the two recorded runs:

| | base_run2 (defaults at commit `5827ef2`) | data_aug3 (current defaults) |
|---|---|---|
| Augmentation | flips, rot90, intensity scale/shift | + Gaussian noise, smoothing, contrast |
| ROI (train and validation crop) | 96 cubed | 128 cubed |
| Early stopping | patience 25, min delta 1e-3 | patience 25, min delta 1e-4 |
| Epoch budget | 300 | 250 (set by `run.sh`) |
| HD95 | not computed | every 15 epochs, 8 scans |

In the current code `use_augmentation` defaults to `True` and `--config base` only changes
the experiment name, so `--config base` and `--config aug` train the same way. To
approximate base_run2, check out `5827ef2` or set `use_augmentation=False`,
`roi_size=(96, 96, 96)` and `early_stopping_min_delta=1e-3` in `TrainingConfig`.

The terminal log of each run prints the configuration that was actually used and is the
record to trust. Defaults that have changed since the runs and do not affect training
results: `use_wandb` (was `False`, now `True`), the wandb project name, and
`checkpoint_interval` (5 for base_run2, 10 since).

### Outputs

```
code/outputs/<run>/
  terminal_log.txt
  run_summary.txt
  checkpoints/best_model.pth      # highest validation Dice so far
  checkpoints/last_model.pth      # most recent epoch
  checkpoints/epoch_XXX.pth       # periodic
  checkpoints/final_model.pth
  checkpoints/training_history.csv
```

Known issue: the `val_hausdorff` column in `training_history.csv` is misaligned (values
for epochs 15, 30, ... are written into rows 1, 2, ...). Read HD95 from
`terminal_log.txt` ("Val HD95:").

### Resuming

```bash
python train.py --config aug --resume_from outputs/<run>/checkpoints/last_model.pth
```

`--resume_from` restores the model and optimiser state and the epoch counter, and nothing
else:

- The scheduler is created fresh. The first resumed epoch runs at the learning rate
  stored in the checkpoint; after it the warm-up and the cosine decay start again from
  their beginning.
- The early-stopping state is saved in each checkpoint but never loaded.
- Best-metric tracking restarts at zero, so the first validation after resuming
  overwrites `best_model.pth`, whatever its Dice.
- The gradient-scaler state is not saved.
- `training_history.csv` is rewritten with the post-resume epochs only.

Neither recorded run was resumed. Copy `best_model.pth` and `training_history.csv`
elsewhere before resuming a run.

## Inference

```bash
cd code
python inference.py \
  --checkpoint outputs/<run>/checkpoints/best_model.pth \
  --data_dir ../data/validation_data \
  --output_dir ../predictions
# optional: --use_tta   (average over three axis flips)
```

- Preprocessing: reorientation to RAS and intensity normalisation as in training, without
  resampling (BraTS volumes are already 1 mm isotropic). Sliding window 128 cubed with
  overlap 0.5 over the whole volume, then argmax.
- Output: `<output_dir>/masks/<case>_seg.nii.gz`, on the voxel grid of the input scan.
  The prediction is mapped back from the model's RAS order to the stored orientation of
  the scan before saving (`reorient_to_reference`). Masks saved before 2026-11-27 lack
  this step and are mirrored left-right; see "Corrections" in `HISTORY.md`.
- With `--output_dir ../predictions` the masks land in `predictions/masks/` at the
  repository root, where the patient picker, `make push` and `make demo` look for them.
- If a `-seg` file exists next to the inputs, a per-case Dice is written to
  `<output_dir>/metrics.csv`: the mean over the labels present in the prediction or in
  the label map. This is a full-volume value under a different definition from the
  validation Dice of training, and it is not part of the reported results.
- The device is CUDA if available, otherwise CPU. `tools/demo.py` can also select Apple
  MPS.

Post-processing (always on from the command line): if a prediction contains fewer than
200 voxels of enhancing tissue (label 3) in total, all of them are relabelled as NETC
(label 1). The rule counts voxels over the whole volume; there is no connected-component
analysis, and the threshold was not validated on this data. Until 2026-11-26 the rule
targeted label 4, the enhancing-tumour value of earlier BraTS editions, which is the
resection cavity in 2024.

## Troubleshooting

| Symptom | Fix |
|---|---|
| "Too many open files" | `ulimit -n 65536` (done in `run.sh`); keep `cache_rate=0` |
| "Pin memory thread exited" in containers | `pin_memory=False` (the default with several workers) |
| `run.sh: /bin/bash^M: bad interpreter` | the file has CRLF line endings; convert to LF |
| CUDA out of memory | a lower profile, or `--batch_size 1` |
| `No module named 'einops'` | `pip install -r code/requirements.txt` (older copies of the file omitted it) |
