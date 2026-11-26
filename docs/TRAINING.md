# Training and Inference

Consolidated from the earlier training guides and code notes.

## Code layout (`code/`)

| File | Role |
|---|---|
| `train.py` | Entry point: presets (`--config base|aug`), hardware profiles, GCS/Vertex flags |
| `training.py` | `Trainer`: epoch loop, sliding-window validation, HD95, checkpoints |
| `data_handling.py` | Scan indexing, MONAI transforms, train/val split, data loaders |
| `models.py` | SwinUNETR factory, model summary, checkpoint loading |
| `losses.py` | Dice + CE loss |
| `metrics.py` | Dice / HD95 via MONAI (`MetricsCalculator`) |
| `logging_utils.py` | Logging, checkpointing, `EarlyStopping` |
| `inference.py` | Prediction on new scans, NIfTI output, optional Dice |
| `run.sh` | Train + infer + summarise one experiment into `outputs/<name>/` |
| `gcs_handle.py`, `vertex_ai_utils.py` | Optional GCP support (see `GCP_DEPLOYMENT.md`) |

Notebooks (not part of the pipeline): `data.ipynb` (data exploration), `seg_overlay.ipynb`
(overlay plots), `unet-smoke.ipynb` (early 3D U-Net smoke test).

## Data layout

```
data/
  training_data1_v2/BraTS-GLI-00005-100/BraTS-GLI-00005-100-{t1n,t1c,t2w,t2f,seg}.nii.gz
  training_data_additional/...
  validation_data/...            # no -seg files
```

BraTS 2024 GLI labels: `0 background, 1 NETC, 2 SNFH, 3 ET, 4 RC`.
Data is downloaded from Synapse under the BraTS data use agreement and is not
redistributed in this repository.

## Environment

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install torch            # CUDA build matching your driver
pip install -r code/requirements.txt   # monai, nibabel, pandas, scikit-learn, tqdm, wandb
```

`code/requirements.txt` is unpinned; pin versions before relying on it for reproduction.

## Train

```bash
cd code
./run.sh my_experiment        # runs train.py --config aug --profile auto, then inference
```

Or directly:

```bash
python train.py --config aug --profile auto
python train.py --config base --profile consumer_mid --epochs 100
python train.py --resume_from outputs/<run>/checkpoints/last_model.pth
```

Hardware profiles (`--profile`): `h100`, `a100`, `consumer_high`, `consumer_mid`,
`consumer_low`, `cpu`, or `auto`. On H100 the batch size is 2 with 4 accumulation steps
(effective 8); consumer profiles use batch size 1.

### Presets and the two recorded runs

The defaults in `TrainingConfig` (`train.py`) changed between the two recorded runs:

| | base_run2 (code at `dcb0199`) | data_aug3 (current defaults) |
|---|---|---|
| Augmentation | flips, rot90, intensity scale/shift | + Gaussian noise, smoothing, contrast |
| ROI (train and val crop) | 96 cubed | 128 cubed |
| Early stopping | patience 25, min delta 1e-3 | patience 25, min delta 1e-4 |

In the current code `use_augmentation` defaults to `True` and `--config base` only changes
the experiment name, so `--config base` and `--config aug` train the same way. To
reproduce base_run2, check out `dcb0199` or set `use_augmentation=False`,
`roi_size=val_roi_size=(96, 96, 96)` and `early_stopping_min_delta=1e-3`.

Common: SwinUNETR (feature size 48), Dice+CE, AdamW lr 1e-4, cosine with 10 warm-up
epochs, AMP, 1 mm spacing, 80/20 split with seed 42, HD95 every 15 epochs on 8 batches
(data_aug3 only).

### Outputs

```
code/outputs/<run>/
  terminal_log.txt
  run_summary.txt
  checkpoints/best_model.pth      # highest val Dice - use for inference
  checkpoints/last_model.pth      # resume point, includes early-stopping state
  checkpoints/epoch_XXX.pth       # periodic
  checkpoints/training_history.csv
```

Known issue: the `val_hausdorff` column in `training_history.csv` is misaligned (values
for epochs 15, 30, ... are written into rows 1, 2, ...). Read HD95 from
`terminal_log.txt` ("Val HD95:").

## Inference

```bash
cd code
python inference.py \
  --checkpoint checkpoints/data_aug3/best_model.pth \
  --data_dir ../data/validation_data \
  --output_dir inference/my_run
# optional: --use_tta
```

Writes `<subject_id>_seg.nii.gz` per scan, aligned to the input affine. If a `-seg` file
exists next to the inputs, the mean 4-label Dice is appended to a metrics CSV.

Post-processing (on by default): an enhancing-tissue region (label 3) smaller than 200
voxels is relabelled as NETC (label 1), since small ET islands are usually false positives.
Until 2026-11-26 the rule targeted label 4 (the BraTS 2021 ET value, which is the resection
cavity in 2024); the masks saved under `code/inference/` were produced with that old rule.

## Troubleshooting

| Symptom | Fix |
|---|---|
| "Too many open files" | `ulimit -n 65536` (done in `run.sh`); keep `cache_rate=0` |
| "Pin memory thread exited" in containers | `pin_memory=False` (default) |
| `run.sh: /bin/bash^M: bad interpreter` | file has CRLF line endings; convert to LF |
| CUDA OOM | lower profile, or `--batch_size 1` |

## Results

See `HISTORY.md` for the runs, numbers and the caveats on how validation Dice was measured.
