# Project History

A dated record of what was built in Hitbase-MRI, what worked, and what did not.

Two kinds of statement are kept apart in this document:

- **Results from 2025.** Every training number comes from files tracked in this
  repository: the terminal logs under `code/outputs/` and
  `code/checkpoints/data_aug3/training_history.csv`. Values are quoted to the four decimal
  places the logs print. Nothing was recomputed afterwards.
- **Corrections from 2026.** The audit of 2026-11-26 (phase 8) and the release preparation
  of 2026-11-27 (section "Corrections") found and fixed errors in the code around the
  model. They do not change any training number. Where a correction changes how an earlier
  statement should be read, that statement points to it.

This is a research prototype. Nothing here has been validated for clinical
decision-making. The remaining limitations are listed in [LIMITATIONS.md](LIMITATIONS.md).

---

## Summary

| Phase | Dates | Outcome |
|---|---|---|
| 0. Data exploration | 2025-10-11 | BraTS 2024 GLI data indexed, notebooks for visualisation |
| 1. Training pipeline | 2025-11-06 | Modular MONAI SwinUNETR pipeline, hardware profiles, early stopping |
| 2. Baseline runs | 2025-11-06 to 11-07 | base run 1 (log fragment), base_run2: best validation Dice 0.6597 |
| 3. Augmented run + HD95 | 2025-11-19 to 11-20 | data_aug3: best validation Dice 0.7775, HD95 sampled every 15 epochs |
| 4. Inference | 2025-11-19 to 11-22 | 188 masks predicted on the unlabelled BraTS validation set (saved mirrored left-right, see Corrections) |
| 5. PACS bridge (Orthanc + OHIF) | 2025-11-06 to 11-22 | NIfTI to DICOM and DICOM SEG, overlays visible in OHIF (geometry tags wrong, see Corrections) |
| 6. Cloud deployment (GCP) | 2025-11-25 to 2025-12-19 | Cloud Run files for API and PACS on side branches; GCS and Vertex AI training code; not verifiable from this repository |
| 7. Custom viewer | 2026-01-20 to 01-21 | React + FastAPI + SQLite viewer with 2D slice overlay |
| 8. Audit and cleanup | 2026-11-26 | Label mapping fixed, dependencies repaired, docs consolidated |
| Corrections | 2026-11-27 | Mask orientation, DICOM geometry, SEG content and viewer orientation fixed and checked; release preparation |

Validation Dice is a crop-based mean over labels, measured on a per-scan split in which
85% of the validation scans share a patient with the training set. The exact definition
and its consequences are under "What did not / caveats" in phase 3.

## About this repository's history

The public repository is a filtered copy of the private development repository. It holds
the same 73 commits made up to 2026-11-26, on the same branches, with their original
dates, authors and messages; the release-preparation commits of 2026-11-27 come after
them.

- Removed from every commit: BraTS-derived files (NIfTI scans and masks, converted DICOM),
  model weights, `node_modules` and build output, notebook cell outputs (they embedded
  scan images), a company logo image, a cloud quota dump and a zip archive of code.
- Redacted: a cloud project number in URLs (now `PROJECT_NUMBER`) and a local Windows user
  path.
- Three commits that only touched removed files are now empty (`4313bcf`, `8b39a40`,
  `f56d70b`). They were kept so that the timeline is unchanged.
- Commit hashes therefore differ from those of the private repository. The hashes cited
  below are the public ones.
- The two terminal logs under `code/outputs/*/terminal_log.txt` had their intermediate
  tqdm progress-bar lines removed on 2026-11-27 (18.4 MB to 169 KB and 18.0 MB to 184 KB).
  Every metric line is unchanged and the parsed values are identical before and after.
  The full logs remain in the Git history.

The side branches `frontend`, `gcp-deploy`, `gcp-deploy-all`, `list` and `inference`, and
the tags `archive/frontend` and `archive/gcp-deploy-all`, are kept as a record and are
not maintained.

---

## Phase 0 - Data exploration (2025-10-11)

Commits: `3b861b5` .. `88909ee`.

- Dataset: BraTS 2024 adult glioma, post-treatment (BraTS-GLI). Four MR modalities per
  scan (`t1n`, `t1c`, `t2w`, `t2f`) and a label map with
  `0 = background, 1 = NETC, 2 = SNFH, 3 = ET, 4 = RC`.
- Scans are indexed per timepoint: `BraTS-GLI-<patient>-<timepoint>`, so one patient can
  contribute several scans (e.g. `02095-100`, `02095-101`, `02095-102`).
- Local data: 1,350 labelled scans in `training_data1_v2` and 271 in
  `training_data_additional` (1,621 labelled scans from 731 patients). 188 scans in
  `validation_data` have no labels.
- First artefacts: exploration notebooks (`code/data.ipynb`; `code/demo.ipynb`, which
  exists only in commits `88909ee` to `a3c63b5`) and a small 3D U-Net smoke test
  (`code/unet-smoke.ipynb`, added in `ffc73f7`). Notebook outputs and the smoke-test
  weights are not in the repository.

## Phase 1 - Training pipeline (2025-11-06 to 2025-11-07)

Commits: `ffc73f7` training scripts, `5827ef2` retraining / refactor.

- Model: MONAI `SwinUNETR`, 4 input channels, 5 output classes, `feature_size=48`
  (62,192,039 parameters), trained from scratch without pretrained weights.
- Loss: MONAI `DiceCELoss` with weights 0.5 / 0.5, softmax and squared predictions in the
  Dice denominator. `include_background=False` removes the background channel from the
  Dice term only; the cross-entropy term is computed over all five classes
  (`code/losses.py`).
- Optimiser: AdamW, lr 1e-4, weight decay 1e-5, batch size 2 with 4 accumulation steps
  (effective 8), mixed precision (bfloat16 on the H100), gradient clipping 1.0.
- Schedule: linear warm-up over 10 epochs, then cosine decay, stepped once per epoch over
  the epoch budget (`code/train.py`). The warm-up starts at zero, so the first epoch runs
  with learning rate 0 (the logs show `lr=0.000000` for it) and the peak is reached in
  the eleventh epoch. Because both runs stopped early, the learning rate had decayed only
  to about 7.5e-5 (base_run2) and 7.0e-5 (data_aug3) when they ended.
- Preprocessing (`code/data_handling.py`): reorientation to RAS, resampling to 1 mm
  isotropic spacing, z-score normalisation per modality over non-zero voxels, and a
  uniformly random ROI crop (not centred on the tumour).
- Validation: one random ROI crop per validation scan (the `val` transforms include
  `RandSpatialCropd`), passed through sliding-window inference with a 128-cubed window
  and overlap 0.5, which for a crop of that size or smaller is a single forward pass.
  Dice is MONAI `DiceMetric(include_background=False)`; see phase 3 for how it averages.
- Engineering: hardware profiles (`h100`, `a100`, `consumer_*`, `cpu`), early stopping
  (patience 25), best/last/periodic checkpointing, and a `run.sh` wrapper that logs
  everything to `outputs/<run>/terminal_log.txt` and writes `run_summary.txt`.
- Data-loading fixes that came out of this phase: `CacheDataset` disabled ("too many open
  files"), `pin_memory` disabled with multiple workers (container crashes),
  `ulimit -n 65536` in `run.sh`.
- Split: `train_test_split(test_size=0.2, random_state=42)` over scans gives 1,296
  training and 325 validation scans. The split is per scan, not per patient (phase 3).

Both recorded runs trained on a single NVIDIA H100 80 GB server. The GPU model,
CPU count and UTC timestamps are in the terminal logs; the provider is not recorded.

## Phase 2 - Baseline runs (2025-11-06 to 2025-11-07)

### Base run 1

- Source: `code/outputs/log_baserun1.txt` (62 lines; only epochs 1-6 survive). Its
  configuration was not recorded.
- Best validation Dice in the surviving log: **0.4838 at epoch 6**. The rest of the run
  was not preserved, so it is reported only as evidence that the pipeline learns.

### base_run2

- Configuration, as printed at the top of the log: `use_augmentation False` (flips,
  90-degree rotations, intensity scale/shift only), ROI 96 x 96 x 96, early-stopping min
  delta 0.001, epoch budget 300. These are the defaults committed in `5827ef2`. The
  defaults were later changed to the data_aug3 settings, so `--config base` in the current
  code no longer reproduces this run.
- Started 2025-11-06 19:07 UTC, stopped by early stopping after **107 epochs**
  (6 h 26 min, about 3.6 min per epoch).
- Best validation Dice **0.6597 at epoch 82**; final 0.6238. Source:
  `code/outputs/base_run2/terminal_log.txt`. The run's `training_history.csv` is not
  tracked; the author's local copy agrees with the log on all 107 epochs to 4 decimal
  places.
- Progression: 0.0192 (epoch 1), 0.5305 (10), 0.5763 (25), 0.6219 (50), 0.6365 (75).
- No HD95 was logged in this run.
- The pipeline then predicted masks for the 188 unlabelled `validation_data` scans
  (phase 4).

## Phase 3 - Augmented run and HD95 (2025-11-19 to 2025-11-20)

Commits: `d453e56` use hd95 again, `49a8ad5` improved inference metrics. The
configuration printed in the data_aug3 log (ROI 128, augmentation on, HD95 settings)
first appears as committed defaults in `d80b96a` on 2025-11-22, three days after the run
started. The run therefore used working-tree code that is not pinned to one commit; the
log is the record of its configuration.

### Why HD95 was added

Dice measures volume overlap and is insensitive to where the errors are. The 95th
percentile Hausdorff distance (HD95) measures boundary error in millimetres and is
reported next to Dice in BraTS, so it was re-enabled for this run. Because it is
expensive on 3D volumes, it was computed every 15 epochs on the crops of the first 8
validation scans only (`hd95_epoch_interval=15`, `hd95_max_batches=8`).

### data_aug3

- Configuration, as printed in the log: light augmentation plus Gaussian noise (p=0.2),
  Gaussian smoothing (p=0.2) and contrast adjustment (p=0.3, gamma 0.7-1.5); ROI
  128 x 128 x 128; early-stopping min delta 0.0001; epoch budget 250.
- Started 2025-11-19 16:33 UTC, stopped by early stopping after **99 epochs**
  (12 h 5 min, about 7.3 min per epoch).
- Best validation Dice **0.7775 at epoch 74**; final 0.7604. The checkpoint of that epoch
  is `best_model.pth` (754 MB, sha256
  `938c92c0dea7a14bdfba4b1fb10a9fdf74776ca5afdf4007af059a141a9399cd`). It is not
  published; see `LIMITATIONS.md`.
- Progression: 0.0039 (epoch 1), 0.6565 (10), 0.7374 (25), 0.7487 (50), 0.7769 (75).
- HD95 from the terminal log (crops of 8 validation scans, mm):

  | Epoch | 15 | 30 | 45 | 60 | 75 | 90 |
  |---|---|---|---|---|---|---|
  | HD95 | 7.34 | 6.92 | 18.59 | 4.55 | 2.80 | 4.94 |

  The series is not monotonic, and the way it is aggregated (below) makes it a rough
  trend indicator only.

### What worked

- With stronger augmentation and the larger ROI, best validation Dice was 0.7775 against
  0.6597 for base_run2, and the model reached 0.7374 by epoch 25 against 0.5763. The
  caveats below limit what this comparison shows.
- Early stopping ended both runs well before their epoch budget (107 of 300 and 99 of 250
  epochs).

### What did not / caveats

- **How validation Dice is averaged.** `DiceMetric(include_background=False)` with MONAI's
  default `ignore_empty=True` is applied to the argmax prediction of one random crop per
  scan. Per scan, Dice is averaged over only those of the four labels that are present in
  the crop's reference mask, so predicting a label that is absent from the crop is not
  penalised, and a crop without any labelled voxel is left out. The per-scan values are
  then averaged over the validation scans. Because the crops are random, the value has
  sampling noise from epoch to epoch, and "best" is the maximum of a noisy series.
- **Not BraTS scores.** This is not the official region-wise (whole tumour, tumour core,
  enhancing tissue) or lesion-wise BraTS metric, so it cannot be compared with challenge
  leaderboards. Full-volume Dice per case was never part of the reported results.
- **The two runs are not like-for-like.** base_run2 was validated on random 96-cubed
  crops and data_aug3 on random 128-cubed crops. The difference between 0.6597 and 0.7775
  mixes augmentation, training ROI and validation crop size. Each configuration was run
  once, so run-to-run variance is unknown.
- **Split is per scan, not per patient.** Follow-up scans of the same patient can be in
  both training and validation. Re-creating the split from file names
  (`tools/report_results.py`, no model run) shows that **276 of the 325 validation scans
  (85%) belong to a patient who also has a scan in training**; 49 scans from 38 patients
  are patient-disjoint. Validation Dice is therefore optimistic about generalisation to
  new patients. Per-scan list: `docs/results/split_audit.csv`.
- **No held-out labelled test set.** The only scores are the validation numbers logged
  during training. The official `validation_data` has no public labels.
- **HD95 aggregation.** `MetricsCalculator.__call__` (`code/metrics.py`) aggregates the
  Hausdorff metric cumulatively without a reset between scans, and `Trainer.validate`
  (`code/training.py`) averages those running means. The logged value is a mean of
  cumulative means in which the first scan carries about a third of the weight.
- **HD95 CSV bug.** `training_history.csv` for data_aug3 has six `val_hausdorff` values in
  rows 1-6. They are the epoch 15, 30, ..., 90 values above, written into the wrong rows
  because the HD95 list is shorter than the epoch list. The terminal log is the correct
  source.
- An earlier README (commit `d80b96a`) stated "Epoch 74: ... HD95: 3.40". HD95 was not
  scheduled at epoch 74 and no log contains this value. It is unverified and is not used
  anywhere.

## Phase 4 - Inference (2025-11-19 to 2025-11-22)

Commits: `49a8ad5`, `a99fdb8` masks overlay, `e844d5e` no space inference.

- `code/inference.py`: full-volume sliding-window inference from a checkpoint (128-cubed
  window, overlap 0.5), optional flip test-time augmentation, one NIfTI mask per scan,
  optional per-subject Dice when a label file exists.
- Both pipeline runs predicted the 188 unlabelled `validation_data` scans with test-time
  augmentation enabled (recorded at the end of the two terminal logs). The masks are
  BraTS-derived and are not part of this repository.
- **Mirrored masks.** At the time the output was described as aligned to the input affine.
  It was not: every mask saved by `code/inference.py` before 2026-11-27 is mirrored
  left-right, and the per-subject Dice it wrote was invalid. See Corrections, item 1.
- `code/inference/nospace/metrics.csv` (in the history from `d1fab39` until it was removed
  in `461e11d`) reports Dice 0.9997 for one scan, `BraTS-GLI-02095-101`. That scan is in
  `validation_data` and has no ground truth, so the value compares the prediction with a
  previously generated mask, not with a label. **It is not a valid result.**
- `code/seg_overlay.ipynb` renders matplotlib overlays of predictions on MRI slices.
- **Post-processing bug.** `inference.py` applies `post_process_predictions`
  (`code/metrics.py`) by default. It was written for the older BraTS convention in which
  label 4 was enhancing tumour: if the whole prediction had fewer than 200 voxels of label
  4, they were relabelled to 1. In BraTS 2024 label 4 is the resection cavity, so small
  predicted cavities became NETC. Fixed on 2026-11-26 (`a1223d6`): the rule now targets
  label 3 (ET). It counts all ET voxels of a prediction; there is no connected-component
  analysis, and the threshold of 200 was never validated. The masks saved in 2025 predate
  the fix. On 2026-11-26 none of the 376 local masks had 1 to 199 voxels of label 4,
  which is consistent with the old rule having been applied.
- Region-wise metrics (ET / TC / WT / RC Dice and HD95) were listed as planned in the
  project notes of the time (for example `CLAUDE.md` at commit `277f444`) and were never
  implemented. `inference.py` computes only a mean Dice over the labels present in the
  prediction or the label map (`compute_multiclass_dice`).

## Phase 5 - PACS bridge: Orthanc + OHIF (2025-11-06 to 2025-11-22)

Commits: `e88efdc` Docker image for PACS and OHIF, `d38cc81`, `d80b96a`, `1fae483`,
`afbd38c`, `5ff3edf` overlay finally pushed, `d1fab39` fixed OHIF and Orthanc for overlay.

Goal: show the MR series and the model's masks in a standard DICOM viewer.

- `api/dicom_converter.py`: NIfTI to DICOM MR series (pixel spacing, slice thickness,
  orientation and position taken from the NIfTI affine; one StudyInstanceUID and one
  FrameOfReferenceUID per scan) and label map to DICOM SEG with `highdicom`, at that time
  one SEG object per tumour class.
- `api/orthanc_client.py`: uploads to Orthanc over REST.
- `api/main.py` + `api/static/index.html`: FastAPI patient picker (port 8000) that converts
  on demand, caches DICOM in `dicom_cache/`, uploads, and opens OHIF.
- `pacs-bridge/docker-compose.yml`, as it was then: Orthanc with plugins (8042
  REST/DICOMweb, 4242 DICOM), an nginx CORS proxy (8080) and a separate OHIF container
  (3010).

Problems solved along the way (recorded in the fix notes of the time, for example
`FIXES_APPLIED.md` and `DICOM_UID_FIX.md` at commit `277f444`):

- `FileDataset(filename=...)` constructor error in pydicom.
- Invalid UIDs: hex characters in hash-derived UIDs; switched to digit-only suffixes.
- DICOM VR length violations (StudyID > 16 chars, SeriesDescription > 64 chars).
- Port mismatches (OHIF 3000 vs 3010) across config, scripts and docs.
- SEG creation failures; resolved by writing one binary SEG per class (`d1fab39`).
- CORS between the OHIF container and Orthanc; handled by the nginx proxy.

Outcome: overlays displayed in OHIF on 2025-11-22 (`5ff3edf`, `d1fab39`). The overlay
lined up with the scan because the MR series and the SEG carried the same wrong geometry
tags; see Corrections, item 2.

Finding from the 2026-11-26 audit: the compose file ran `ohif/viewer:latest` on port
3010, which the audit identified as the legacy OHIF v2 build; it ignores the v3-style
`ohif-config.js` that was mounted into it. This was not re-checked on 2026-11-27, the
container having been removed. The Orthanc image ships its own OHIF v3 plugin
(with MPR and 3D layouts) at `http://localhost:8042/ohif/`, plus VolView and the Stone web
viewer, so the multi-planar and 3D views of that period came from these built-in plugins.

## Phase 6 - Cloud deployment on GCP (2025-11-25 to 2025-12-19)

The serving-side work is on side branches that fork from `main` at `277f444`
(2025-11-25) and form one chain: `gcp-deploy` (`85b8160` .. `1db4552`), `gcp-deploy-all`
(`6b04509` .. `a57bee5`), `list` (up to `8b39a40`) and `frontend` (`4ddb78a` ..
`9c2966e`). The training-side code was added to `main` in `4de3f9e` (2026-01-20).

- `infra/Dockerfile.api`, `Dockerfile.orthanc`, `Dockerfile.ohif`: the API, Orthanc and
  OHIF as separate Cloud Run services. The API image copied `api/demo_data`, which was
  BraTS-derived and is absent from the public history, so that image cannot be built from
  this repository as it stands.
- `api/gcs_data_handler.py` (`01ca123`): load scans and masks from a GCS bucket with a
  local fallback; `api/static/index.html` grew into a single-page UI that rendered GCS
  data (`bd38aed` .. `a57bee5`).
- A separate React/TypeScript frontend and a `cloudbuild.yaml` were added on the
  `frontend` branch (`4ddb78a`, `d4c8de8`). It is a different application from the
  viewer in `frontend/` on `main` (phase 7).
- The branches contain notes describing a Cloud Run deployment (for example
  `GCP_DEPLOYMENT_STATUS.md` on `frontend`). Whether and for how long those services ran
  cannot be verified from this repository, and no service URL should be assumed to work.
- Training side (`4de3f9e`, on `main`): `code/gcs_handle.py` (GCS I/O, parallel
  downloads, local-SSD cache), `code/vertex_ai_utils.py` (Vertex AI detection and Vizier
  metric reporting), and `Dockerfile.vertex`, `vertex_ai_config.yaml`, `deploy_to_gcp.sh`
  (now in `deploy/gcp/`). There is no record of a Vertex AI or Vizier job having been
  run; both training runs above used the H100 server. See `GCP_DEPLOYMENT.md` for what
  would have to change before these files could be used.

The side branches predate the GCS and Vertex training files on `main` and all fixes made
in 2026 (label mapping, mask orientation, DICOM geometry), and they are not maintained.

## Phase 7 - Custom viewer (2026-01-20 to 2026-01-21)

Commits on `main` (the `viewer` branch points at the same history): `414f5a4`,
`4de3f9e`, `f707d90` custom work, `1b95952` front on React + DICOM bridge, plus work
committed on 2026-11-26 (`e6b6d6b`).

Motivation: a viewer under full control, without depending on OHIF and Orthanc.

- Backend: `api/routers/metadata.py` (patients, studies, NIfTI upload),
  `api/routers/volumes.py` (volume metadata, per-slice binary data, segmentation colormap),
  `api/services/`, and a SQLite database in `data/viewer_db/viewer.db`
  (patients, studies, series, volumes, segmentation labels).
- Frontend (`frontend/`): React 18, Vite, Tailwind, Zustand, TanStack Query. Patient
  sidebar, upload modal, 2D axial slice viewer drawn on a canvas, window/level, slice
  navigation, segmentation overlay with per-label toggles, keyboard shortcuts.
- Limitations: axial view only, no MPR, no 3D rendering, no model inference from the UI
  (it displays existing masks).
- As built, the viewer drew slices in file storage order under fixed orientation letters
  that did not match them. See Corrections, item 4.

## Phase 8 - Audit and cleanup (2026-11-26)

- **Label mapping fixed** (`dd136db`). The DICOM SEG converter, the SQLite default
  labels, the API schema examples and the React legend all used `1 = ET, 3 = NETC`. A
  one-off check on 15 ground-truth scans (script not in the repository) gave a mean t1c
  intensity of +2.11 SD above normal brain for label 3 (enhancing) and -0.26 SD for
  label 1, which confirms the BraTS 2024 convention `1 = NETC, 2 = SNFH, 3 = ET, 4 = RC`.
  All four places were corrected, keeping the class colours (NETC green, SNFH yellow, ET
  red, RC blue). Training and inference were not affected: they work on label indices,
  not names.
- **Dependencies.** `api/requirements.txt` pinned `highdicom 0.22`, which uses
  `np.float_`; NumPy 2 removed it, so SEG creation failed on fresh installs. A
  `numpy<2.0` pin (`265fa05`) was replaced the same day by `highdicom>=0.23` with support
  for pydicom 2.4 to 3 (`1a867b0`); there is no NumPy pin now. `sqlalchemy[asyncio]` 2.0
  and `aiosqlite`, which the custom viewer's database needs, had never been listed and
  were added.
- **Results report.** `tools/report_results.py` rebuilds the results table, training
  curves, HD95 table and split audit from the existing logs (CPU only, no model loaded).
  Output: `docs/results/`, `docs/img/`.
- **Inference post-processing fixed** (`a1223d6`). The small-region rule now targets ET
  (label 3) instead of label 4 (RC); see phase 4.
- **PACS** (`dd136db`, `e933141`). SOPInstanceUIDs are now deterministic, so re-uploading
  a scan no longer duplicates it. Orthanc's storage now lives in the mounted
  `pacs-bridge/orthanc-db/`; before, it lived inside the container and was lost whenever
  the container was recreated. The Orthanc image was pinned to
  `jodogne/orthanc-plugins:1.12.9`, the standalone OHIF container was removed, and the
  patient picker opens Orthanc's built-in OHIF v3.
- **macOS / Linux setup** (`461e11d`, `5790b0e`, `450e290`). The Windows `.bat` scripts
  were replaced by a `Makefile` backed by `scripts/*.sh`, and `tools/push_to_pacs.py`
  loads a case or a predicted mask into Orthanc. GCP files moved to `deploy/gcp/`,
  training requirements to `code/requirements.txt`. The frontend's TypeScript errors were
  fixed.
- **Repository hygiene.** Local tool folders and `node_modules/` ignored; the predicted
  masks under `code/inference/` untracked (`f56d70b`).

## Corrections (2026-11-27)

Found and fixed during release preparation. None of them changes a training or validation
number in phases 2 and 3. The checks named here were run on 2026-11-27; `make check`
repeats the geometry checks on synthetic volumes without any data.

### 1. Saved prediction masks were mirrored left-right

- **What was wrong.** Preprocessing reorients every scan to RAS
  (`Orientationd(axcodes="RAS")` in `code/data_handling.py`). BraTS 2024 files are stored
  in LAS. `code/inference.py` wrote the RAS-ordered prediction with the original LAS
  affine, which mirrors the mask left-right.
- **What is affected.** Every mask saved by `code/inference.py` before the fix, including
  the 2025 masks of phase 4 and anything displayed from them. The optional per-subject
  Dice that `inference.py` wrote to `metrics.csv` compared an RAS-ordered prediction with
  the LAS-ordered label, so those values were invalid; they are not among the reported
  results.
- **What is not affected.** Training and validation Dice: image and label are reoriented
  together in the training pipeline.
- **Fix.** `reorient_to_reference` in `code/inference.py` maps the prediction back to the
  voxel order of the scan on disk before it is saved or scored. No resampling is involved.
- **Evidence.**
  1. `tools/check_geometry.py`: round trip against MONAI's own `Orientation` transform
     for volumes stored as RAS, LAS, LPS, PSR and ILA.
  2. Fresh inference on `BraTS-GLI-00005-100` with the data_aug3 checkpoint: mean Dice
     against ground truth 0.587 as saved and 0.000 after an x-flip. This is one
     training-split case under a different Dice definition and is not a result.
  3. Fresh inference on `BraTS-GLI-02073-100` agrees with the mask saved in 2025 only
     after x-flipping the old mask (Dice 0.958 flipped, 0.000 unflipped). The cause of
     the remaining difference is UNVERIFIED: the 2025 run used flip test-time
     augmentation, the old post-processing rule and CUDA, and the fresh run used none of
     them (no test-time augmentation, the current rule, Apple MPS).
  4. All 571 masks saved locally in 2025 (four inference runs, all on the unlabelled
     official validation cases) were checked one by one. Each has the affine and shape
     of its scan, each scan is stored in LAS, and the transform derived from the scan's
     affine is an x-flip. Mean z-scored FLAIR inside predicted SNFH is higher after the
     transform for every mask (median 0.15 as saved, 1.69 after; smallest per-mask gain
     0.49), and mean z-scored T1c inside predicted ET is higher for all 539 masks with
     at least 50 ET voxels (median 0.10 as saved, 1.65 after).
- **Existing masks.** The 2025 masks are local files and were never part of the public
  repository. Corrected copies were written next to them only where the check above
  established the transform (all 571); the original files were left unchanged.

### 2. DICOM geometry tags did not describe the pixels

- **What was wrong.** `api/dicom_converter.py` wrote NIfTI direction vectors (RAS) into
  DICOM tags (LPS) without conversion and swapped the row and column direction cosines.
  ImageOrientationPatient and ImagePositionPatient therefore did not describe the pixel
  data: slices appeared rotated and the orientation markers were wrong. MR and SEG were
  wrong in the same way, so overlays still lined up and the problem went unnoticed.
- **Fix.** `axial_frames_and_geometry` reorients every volume to the closest RAS voxel
  order from its own affine and writes standard axial slices: columns toward patient
  Left, rows toward Posterior, slices Inferior to Superior. MR series and SEG use the same
  function.
- **Evidence.** `tools/check_geometry.py` (`make check`) finds voxel-exact agreement of
  position and value between NIfTI and DICOM MR, and between the NIfTI mask and the DICOM
  SEG frames, for synthetic volumes stored as RAS, LAS, LPS, PSR and ILA, each also with
  an 8 degree oblique affine, and for one real case (`BraTS-GLI-00005-100`, four
  modalities and ground truth). As a negative control, the previous converter fails the
  same check, with positions off by up to 70.6 mm on the 11 x 14 x 9 synthetic volume.
  In OHIF the converted case shows anterior up and patient right on screen left, with
  consistent A and R markers.

### 3. DICOM SEG content

- **Before.** One binary SEG file per class. Every object, ground truth included, was
  stamped algorithm type AUTOMATIC, algorithm name "Swin-UNETR" and manufacturer
  "BraTS AI", with property type "Neoplasm" under code values that do not match their
  meanings (DCM 126105; SCT 86049000).
- **Now.** One SEG object per mask source, with one segment per class present:

  | | Ground truth | Model output |
  |---|---|---|
  | Series number | 1000 | 2000 |
  | Series description | SEG ground truth (BraTS 2024 reference annotation) | SEG model prediction (SwinUNETR, research use only) |
  | Segment labels | e.g. "NETC (ground truth)" | e.g. "NETC (prediction)" |
  | Algorithm type | SEMIAUTOMATIC | AUTOMATIC |
  | Algorithm family | DCM 123109 "Manual Processing" | DCM 123110 "Artificial Intelligence" |

- Property types are the nearest SNOMED CT concepts and are approximations: NETC Necrosis
  (6574001), SNFH Edema (79654002), ET Neoplasm (108369006), RC Post-surgical anatomy
  (245849007). The BraTS class name is in the segment label.
- Cached conversions carry `converter_version.txt` and are regenerated when stale.
  `tools/push_to_pacs.py` and the picker replace an existing Orthanc study instead of
  relying on Orthanc keeping the first copy of an instance.

### 4. Custom viewer orientation

- **What was wrong.** The React viewer drew raw array slices and printed fixed L/R/A/P
  letters that did not match them. A duplicate key handler moved two slices per key press.
- **Fix.** The API orients slices from each volume's affine (`DISPLAY_AXCODES` in
  `api/services/volume_service.py`), sends the edge letters in the `X-Slice-Orientation`
  response header, and the frontend draws what it receives. `GET
  /api/volumes/{id}/metadata` reports shape and spacing in display order [sagittal,
  coronal, axial]. The conventions are in `VIEWER_AND_PACS.md`. Uploads can label the
  mask's origin (`segmentation_description`), shown in the overlay panel. The duplicate
  key handler was removed.
- **Evidence.** 1,675 synthetic checks (six stored orientations, marker position, an LAS
  image with RAS and PSR mask overlays, the HTTP layer) and a visual check in a browser
  on a real case. These checks were run during release preparation and are not part of
  `make check`.

### 5. Local security

Orthanc runs without authentication. Its ports are now bound to 127.0.0.1
(`pacs-bridge/docker-compose.yml`); the API binds to 127.0.0.1 and accepts browser
requests only from localhost origins (`api/main.py`); the nginx CORS proxy on port 8080
was removed, since OHIF is served by Orthanc on the same origin; patient and case
identifiers are validated before they are used in paths; and the cache-delete, upload and
delete routes can no longer reach outside their directories. This remains a local
research setup, not a hardened deployment.

### 6. Patient picker

`api/static/index.html` called `/api/patients` and `/api/studies/{id}`, which were
shadowed by the custom viewer's routers, so the picker did not work. Its routes are now
`/api/pacs/cases` and `/api/pacs/studies/{patient_id}`. The picker lists every case
folder under `data/` (locally 1,809: 1,621 with ground truth and 188 official validation
cases without), shows which masks exist, converts on demand and opens OHIF. A model
prediction is included when `predictions/masks/<case>_seg.nii.gz` exists.

### Other release-preparation changes

- **Patient page.** `main` still served the first, single-list patient selector. The
  "BraTS DICOM Console" page built in late November and early December 2025 (last
  version in `bd38aed` on `gcp-deploy-all`) was restored as `api/static/index.html` and
  pointed at the local API: Training / Validation switch, search, per-case mask
  availability and OHIF launch. Emoji and status glyphs were removed from the pages and
  from console output, and the developer-tools overlay from the custom viewer.

- **Demonstration set.** `make demo` (`tools/demo.py`, `tools/demo_cases.txt`) loads ten
  first-timepoint scans from ten patients, drawn from the 49 validation-split scans (38
  patients) whose patient has no scan in the training split. They were chosen by
  farthest-point sampling over ground-truth features only (per-class volumes, class
  presence, tumour centroid), starting from the most typical case; model output was not
  consulted. The scans, masks and any screenshots are not redistributed. The loader
  runs no model unless a checkpoint is passed explicitly; during release preparation
  the ten cases were loaded with ground truth, two of them also with a prediction.
- **Setup.** `environment.yml` creates the `hitbase` conda environment (Python 3.12).
  `code/requirements.txt` has version bounds and lists `einops`, which MONAI's SwinUNETR
  needs and the previous file omitted. wandb is optional (`--no_wandb`, or leave it
  uninstalled; `WANDB_MODE` is honoured). `code/run.sh` prints the settings it uses and
  fails when training fails. `make report` works on a clone without data, and `make check`
  runs the geometry check with no data.
- **Not published.** Trained weights are withheld pending clarification of the BraTS
  redistribution terms, and no BraTS data is included. Reproducing the results requires
  BraTS 2024 GLI from Synapse under its data use agreement.
- **Removed.** About 180 lines of commented-out old functions in `code/inference.py`,
  dead commented blocks in `code/training.py`, `api/test_setup.py`, and three unused
  frontend packages (Cornerstone core and tools, framer-motion).
- **Vertex AI config.** `deploy/gcp/vertex_ai_config.yaml` passed three flags that
  `code/train.py` never defined; they were removed (see `GCP_DEPLOYMENT.md`).
