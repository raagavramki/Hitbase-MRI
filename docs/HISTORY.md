# Project History

A dated record of what was built in Hitbase-MRI, what worked, and what did not.
Numbers come from the committed logs and CSVs (`code/outputs/`, `code/checkpoints/`);
commit hashes refer to this repository.

---

## Summary

| Phase | Dates | Outcome |
|---|---|---|
| 0. Data exploration | 2025-10-11 | BraTS 2024 GLI data indexed, notebooks for visualisation |
| 1. Training pipeline | 2025-11-06 | Modular MONAI SwinUNETR pipeline, hardware profiles, early stopping |
| 2. Baseline runs | 2025-11-06 to 11-07 | base run 1 (partial log), base_run2: best val Dice 0.660 |
| 3. Augmented run + HD95 | 2025-11-19 to 11-20 | data_aug3: best val Dice 0.778, HD95 sampled every 15 epochs |
| 4. Inference | 2025-11-19 to 11-22 | 188 masks predicted on the unlabelled BraTS validation set |
| 5. PACS bridge (Orthanc + OHIF) | 2025-11-06 to 11-22 | NIfTI to DICOM + DICOM SEG, overlays visible in OHIF |
| 6. Cloud deployment (GCP) | 2025-11-25 to 2025-12-19 | Cloud Run deployment of API + PACS; GCS data source; Vertex AI code |
| 7. Custom viewer | 2026-01-20 to 01-21 | React + FastAPI + SQLite viewer with 2D slice overlay |
| 8. Audit and cleanup | 2026-11-26 | Label mapping fixed, dependencies pinned, docs consolidated |

---

## Phase 0 - Data exploration (2025-10-11)

Commits: `3b861b5` .. `94568b8`.

- Dataset: BraTS 2024 adult glioma, post-treatment (BraTS-GLI). Four MR modalities per
  scan (`t1n`, `t1c`, `t2w`, `t2f`) and a label map with
  `0 = background, 1 = NETC, 2 = SNFH, 3 = ET, 4 = RC`.
- Scans are indexed per timepoint: `BraTS-GLI-<patient>-<timepoint>`, so one patient can
  contribute several scans (e.g. `02095-100`, `02095-101`, `02095-102`).
- Local data used for training: 1,350 labelled scans in `training_data1_v2` and 271 in
  `training_data_additional` (1,621 total). 188 scans in `validation_data` have no labels.
- Exploration notebooks (`code/data.ipynb`, `code/demo.ipynb`) and a small 3D U-Net smoke
  test (`brats_unet_epoch50.pth`, 19 MB) were the first artefacts.

## Phase 1 - Training pipeline (2025-11-06 to 2025-11-07)

Commits: `6e30ee4` training scripts, `dcb0199` retraining / refactor.

- Model: MONAI `SwinUNETR`, 4 input channels, 5 output classes, `feature_size=48`
  (62,192,039 parameters).
- Loss: Dice + cross-entropy (`DiceCELoss`, 0.5/0.5, softmax, background excluded).
- Optimiser: AdamW, lr 1e-4, weight decay 1e-5, cosine schedule with 10 warm-up epochs,
  batch size 2 with 4 accumulation steps (effective 8), AMP, gradient clipping 1.0.
- Preprocessing: orientation, 1 mm isotropic spacing, per-channel intensity normalisation,
  random ROI crop.
- Validation: sliding-window inference (overlap 0.5) over one random ROI crop per scan
  (the `val` transforms include `RandSpatialCropd`), Dice averaged over the 4 foreground
  labels (`include_background=False`).
- Engineering: hardware profiles (`h100`, `a100`, `consumer_*`, `cpu`), early stopping
  (patience 25), best/last/periodic checkpointing, `run.sh` wrapper that logs everything to
  `outputs/<run>/terminal_log.txt` and writes `run_summary.txt`.
- Data loading fixes that came out of this phase: `CacheDataset` disabled ("too many open
  files"), `pin_memory` disabled (container crashes), `ulimit -n 65536` in `run.sh`.
- Split: `train_test_split(test_size=0.2, random_state=42)` over scans: 1,296 train / 325
  validation.

All training ran on a single NVIDIA H100 80 GB.

## Phase 2 - Baseline runs (2025-11-06 to 2025-11-07)

### Base run 1

- Source: `code/outputs/log_baserun1.txt` (62 lines, only epochs 1-6 survive).
- Best val Dice in the surviving log: **0.4838 at epoch 6**. The rest of the run was not
  preserved, so it is reported only as a sanity check that the pipeline learns.

### base_run2

- Config `base` with the defaults of the time (`dcb0199`): light augmentation only (flips,
  90-degree rotations, intensity scale/shift), ROI 96 x 96 x 96, early-stopping min delta
  0.001. The defaults were later changed to the data_aug3 settings, so `--config base` in
  the current code no longer reproduces this run.
- Started 2025-11-06 19:07 UTC, stopped by early stopping after **107 epochs**
  (~6.5 h, ~3.6 min/epoch).
- Best val Dice **0.6597 at epoch 82** (`code/checkpoints/base_run2/training_history.csv`).
- Progression: 0.019 (ep 1), 0.531 (ep 10), 0.576 (ep 25), 0.622 (ep 50), 0.637 (ep 75).
- No HD95 was logged in this run (the CSV has no `val_hausdorff` column).
- Inference with this checkpoint produced the 188 masks in `code/inference/base2/`.

## Phase 3 - Augmented run and HD95 (2025-11-19 to 2025-11-20)

Commits: `f232fff` use hd95 again, `710d2aa` improved inference metrics.

### Why HD95 was added

Dice measures volume overlap and is insensitive to where the errors are. The 95th
percentile Hausdorff distance (HD95) measures boundary error in millimetres and is the
second official BraTS metric, so it was re-enabled for this run. Because HD95 is
expensive on 3D volumes, it was computed every 15 epochs on the first 8 validation
batches only (`hd95_epoch_interval=15`, `hd95_max_batches=8`).

### data_aug3

- Config `aug`: light augmentation plus Gaussian noise (p=0.2), Gaussian smoothing
  (p=0.2) and contrast adjustment (p=0.3, gamma 0.7-1.5); ROI 128 x 128 x 128;
  early-stopping min delta 0.0001.
- Started 2025-11-19 16:33 UTC, stopped by early stopping after **99 epochs**
  (~12 h, ~7.3 min/epoch).
- Best val Dice **0.7775 at epoch 74**; this is `code/checkpoints/data_aug3/best_model.pth`
  (sha256 `938c92c0...`, 754 MB, tracked with Git LFS).
- Progression: 0.004 (ep 1), 0.656 (ep 10), 0.737 (ep 25), 0.749 (ep 50), 0.777 (ep 75).
- HD95 from the terminal log (8 validation batches, mm):

  | Epoch | 15 | 30 | 45 | 60 | 75 | 90 |
  |---|---|---|---|---|---|---|
  | HD95 | 7.34 | 6.92 | 18.59 | 4.55 | 2.80 | 4.94 |

### What worked

- Augmentation plus the larger ROI raised best val Dice from 0.660 to 0.778 and the
  model reached 0.737 by epoch 25, versus 0.576 for base_run2.
- Early stopping cut both runs to roughly a third of their epoch budget
  (107/300 and 99/250).

### What did not / caveats

- **HD95 CSV bug.** `training_history.csv` for data_aug3 has six `val_hausdorff` values in
  rows 1-6. They are the epoch 15, 30, ..., 90 values above, written into the wrong rows
  because the HD95 list is shorter than the epoch list. The terminal log is the correct
  source.
- The README note "epoch 74: HD95 3.40" could not be traced to any log; it was probably
  recomputed separately with a one-off script and is unverified.
- **The two runs are not like-for-like.** Validation applies the same random ROI crop as
  training (`RandSpatialCropd` in `val` mode), so base_run2 was validated on random
  96-cubed crops and data_aug3 on random 128-cubed crops. The 0.660 to 0.778 gain mixes
  augmentation, ROI size and validation crop size.
- **Not BraTS region scores.** Val Dice is the mean over the 4 raw labels, not the official
  BraTS regions (whole tumour, tumour core, enhancing tissue), so it cannot be compared to
  challenge leaderboards.
- **Split is per scan, not per patient.** Follow-up scans of the same patient can be in both
  train and validation. Re-creating the split from file names (`tools/report_results.py`,
  no model run) shows **276 of the 325 validation scans (85%) belong to a patient who also
  has a scan in training**; only 49 come from unseen patients. Validation Dice is therefore
  optimistic about generalisation to new patients. Per-scan list:
  `docs/results/split_audit.csv`.
- **No held-out labelled test set.** The only scores are the validation numbers logged
  during training.

## Phase 4 - Inference (2025-11-19 to 2025-11-22)

Commits: `710d2aa`, `4c03bdd` masks overlay, `9931949` no space inference.

- `code/inference.py`: sliding-window inference from a checkpoint, optional TTA, NIfTI
  output aligned to the input affine, optional Dice when a label file exists.
- 188 predicted masks for the unlabelled `validation_data` scans:
  `code/inference/base2/` (base_run2) and
  `code/inference/data_aug3_inference_outputs/masks/` (data_aug3).
- `code/inference/nospace/metrics.csv` reports Dice 0.9997 for one scan
  (`BraTS-GLI-02095-101`). Validation scans have no ground truth, so this compares the
  prediction against a previously generated mask, not a label. **It is not a valid
  result.**
- `code/seg_overlay.ipynb` renders matplotlib overlays of predictions on MRI slices.
- **Post-processing bug.** `inference.py` applies `post_process_predictions` by default
  (`post_process=True`, `inference.py:337`). It was written for the older BraTS convention
  where label 4 was enhancing tumour: if label 4 has fewer than 200 voxels it is relabelled
  to 1. In BraTS 2024 label 4 is the resection cavity, so small predicted cavities become
  NETC. None of the 376 saved masks (`base2/` and `data_aug3_inference_outputs/`) has a
  label-4 region of 1-199 voxels, which is consistent with this having been applied.
  Fixed in the code on 2026-11-26 (the rule now targets label 3, ET); the saved masks
  predate the fix and were not regenerated.
- Per-region metrics (ET/TC/WT/RC Dice and HD95) were planned and later noted as done in
  the project notes, but `inference.py` only implements the 4-label mean Dice
  (`compute_multiclass_dice`).

## Phase 5 - PACS bridge: Orthanc + OHIF (2025-11-06 to 2025-11-22)

Commits: `8a351a2` Docker image for PACS and OHIF, `b3d37ae`, `fdd5696`, `f2e2b83`,
`59469f0`, `b6780b7` overlay finally pushed, `c8cb3c6` fixed OHIF and Orthanc for overlay.

Goal: show the MR series and the model's masks in a clinical DICOM viewer.

- `api/dicom_converter.py`: NIfTI to DICOM MR series (geometry from the NIfTI affine:
  pixel spacing, slice thickness, orientation, position; one StudyInstanceUID and one
  FrameOfReferenceUID per scan) and label map to DICOM SEG with `highdicom`, one SEG
  object per tumour class.
- `api/orthanc_client.py`: uploads to Orthanc over REST.
- `api/main.py` + `api/static/index.html`: FastAPI patient picker (port 8000) that converts
  on demand, caches DICOM in `dicom_cache/`, uploads, and opens OHIF.
- `pacs-bridge/docker-compose.yml`: Orthanc with plugins (8042 REST/DICOMweb, 4242 DICOM),
  nginx CORS proxy (8080), OHIF (3010).

Problems solved along the way (details were in the removed fix logs):

- `FileDataset(filename=...)` constructor error in pydicom.
- Invalid UIDs: hex characters in hash-derived UIDs; switched to digit-only suffixes.
- DICOM VR length violations (StudyID > 16 chars, SeriesDescription > 64 chars).
- Port mismatches (OHIF 3000 vs 3010) across config, scripts and docs.
- SEG creation failures; resolved by writing one binary SEG per class (`c8cb3c6`).
- CORS between OHIF and Orthanc; solved by the nginx proxy.

Outcome: overlays displayed in OHIF on 2025-11-22 (`b6780b7`, `c8cb3c6`).

Finding from the 2026-11-26 audit: the `ohif/viewer` image on port 3010 is the legacy
OHIF v2 build (tag `v4.12.51.21579`, last published 2023-03). It ignores the v3-style
`ohif-config.js` mounted into it. The Orthanc image ships its own OHIF v3 plugin
(Cornerstone3D, with MPR and 3D layouts) at `http://localhost:8042/ohif/`, plus VolView and
the Stone web viewer. The 3D, multi-planar view of the brain with the tumour overlay came
from these built-in plugins.

## Phase 6 - Cloud deployment on GCP (2025-11-25 to 2025-12-19)

Branches `gcp-deploy` (`a3c8861` .. `fdc644a`), `gcp-deploy-all` (`66e4c61` .. `c0d8c2d`),
`frontend` (`d14eb52` .. `c8a46b4`); training-side code merged to `main` in `45863f3`.

- `infra/Dockerfile.api`, `Dockerfile.orthanc`, `Dockerfile.ohif`: the API, Orthanc and
  OHIF as separate Cloud Run services; the API image shipped demo NIfTI data.
- `api/gcs_data_handler.py`: load scans and masks from a GCS bucket with a local fallback;
  `api/static/index.html` grew into a full single-page UI that rendered GCS data
  (`df3e336` .. `b150bff`).
- A React/TypeScript frontend was built with Cloud Build (`40b8dec`).
- The deployment was built from a separate deployment repository that is no longer
  accessible, so the hosted links no longer work.
- Training side (`45863f3`, on `main`): `code/gcs_handle.py` (GCS I/O, parallel
  downloads, local-SSD cache), `code/vertex_ai_utils.py` (Vertex AI detection and Vizier
  metric reporting), `Dockerfile.vertex`, `vertex_ai_config.yaml`, `deploy_to_gcp.sh` (now in `deploy/gcp/`).
  There is no record of a Vertex AI or Vizier job having been run; both training runs
  above used a rented H100.

What did not carry forward: `gcp-deploy-all` forked from an older `main` and deletes later
work (`vertex_ai_utils.py`, `gcs_handle.py`, guides); `frontend` commits `node_modules`
and `dist/`. Neither should be merged as-is.

## Phase 7 - Custom viewer (2026-01-20 to 2026-01-21)

Branch `viewer`: `1bd6ccc`, `45863f3`, `7fb727f` custom work, `3d9f626` front on React +
DICOM bridge, plus previously uncommitted work committed on 2026-11-26.

Motivation: a viewer under full control, without depending on
OHIF/Orthanc.

- Backend: `api/routers/metadata.py` (patients, studies, NIfTI upload),
  `api/routers/volumes.py` (volume metadata, per-slice binary data, segmentation colormap),
  `api/services/`, and a SQLite database in `data/viewer_db/viewer.db`
  (patients, studies, series, volumes, segmentation labels).
- Frontend (`frontend/`): React 18, Vite, Tailwind, Zustand, TanStack Query. Patient
  sidebar, upload modal, 2D axial slice viewer drawn on a canvas, window/level, slice
  navigation, segmentation overlay with per-label toggles, keyboard shortcuts.
- Limitations: axial view only, no MPR, no 3D rendering (Cornerstone3D is a dependency but
  is not used), no model inference from the UI (it displays existing masks).

## Phase 8 - Audit and cleanup (2026-11-26)

- **Label mapping fixed.** The DICOM SEG converter, the SQLite default labels, the API
  schema examples and the React legend all used `1 = ET, 3 = NETC`. On 15 ground-truth
  scans, label 3 has a mean t1c intensity of +2.11 SD above normal brain (enhancing) and
  label 1 has -0.26 SD, which confirms the BraTS 2024 convention
  `1 = NETC, 2 = SNFH, 3 = ET, 4 = RC`. All four places were corrected, keeping the class
  colours (NETC green, SNFH yellow, ET red, RC blue). Training and inference were not
  affected: they work on label indices, not names.
- **Dependencies.** `highdicom 0.22` uses `np.float_`, which NumPy 2 removed; SEG creation
  silently failed on fresh installs. `api/requirements.txt` now pins `numpy<2.0` and adds
  `sqlalchemy[asyncio]` 2.0 and `aiosqlite`, which the custom viewer's database needs but
  were never listed (the API could not start on a fresh install).
- **Results report.** `tools/report_results.py` rebuilds the results table, training
  curves, HD95 table and split audit from the existing logs (CPU only, no model loaded).
  Output: `docs/results/`, `docs/img/`.
- **Frontend on macOS.** `frontend/node_modules` had been installed on Windows (Windows-only
  native Rollup binary); reinstalled with `npm ci`.
- **Images pinned** in `pacs-bridge/docker-compose.yml`: `jodogne/orthanc-plugins:1.12.9`
  (the release current in November 2025) and `ohif/viewer:v4.12.51.21579` (identical to
  the old `latest`).
- **Repository hygiene.** Line endings normalised to LF (CRLF broke `run.sh` on macOS/Linux),
  local tool folders and `node_modules/` ignored, Git LFS installed for the model weights,
  previously uncommitted viewer work committed, deployment remote removed.
- **Inference post-processing fixed.** The small-region rule now targets ET (label 3)
  instead of label 4 (RC); see phase 4. Saved masks were not regenerated.
- **macOS setup.** The six Windows `.bat` scripts were replaced by a `Makefile`
  (`make setup / start / stop / status / push / report`) backed by `scripts/*.sh`, and
  `tools/push_to_pacs.py` loads any case or predicted mask into Orthanc. GCP files moved
  to `deploy/gcp/`, training requirements to `code/requirements.txt`; one-off scripts and
  the unused OHIF v2 config were removed. The frontend's 5 TypeScript errors were fixed,
  so `npm run build` passes.
- **PACS.** SOPInstanceUIDs are now deterministic, so re-uploading a scan no longer
  duplicates it. Orthanc's storage now lives in the mounted `pacs-bridge/orthanc-db/`
  (before, it lived inside the container and was lost whenever the container was
  recreated, which is why the earlier studies were gone). The standalone OHIF v2 container
  was removed; the patient picker opens Orthanc's built-in OHIF v3. Three cases were
  re-pushed with correct labels: `BraTS-GLI-00528-101` and `BraTS-GLI-00005-101` (ground
  truth) and `BraTS-GLI-02073-100` (data_aug3 prediction).
- **Repository size.** The predicted masks under `code/inference/` were untracked (kept on
  disk, ignored by git).
