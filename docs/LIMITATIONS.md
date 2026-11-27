# Limitations

The explicit record of what this project does not show, as of 2026-11-27. Nothing in this
repository is validated for clinical decision-making: not the model, not the masks, not
the DICOM output and not the viewers.

## Evaluation

- **No test set.** The only scores are validation Dice values logged during training in
  2025. No labelled data was held out, and the official BraTS validation set (188 local
  cases) has no public labels.
- **Patient leakage.** The 1,621 labelled scans (731 patients) were split at random per
  scan into 1,296 for training and 325 for validation. 276 of the 325 validation scans
  (85%) come from patients who also have a scan in training; 49 scans from 38 patients
  are patient-disjoint. The reported Dice is optimistic for unseen patients, and best
  checkpoints and early stopping were selected on this same set.
- **Crop-based metric.** Dice was computed on one random crop per validation scan
  (128-cubed for data_aug3, 96-cubed for base_run2), never on whole volumes. Per scan it
  is averaged over the labels present in the crop's reference mask, so predicting an
  absent label is not penalised. Random crops add sampling noise from epoch to epoch.
- **Not the BraTS metrics.** No region-wise (WT / TC / ET) and no lesion-wise scores were
  computed, so the numbers cannot be compared with challenge results.
- **No full-volume evaluation.** A single fresh full-volume inference on 2026-11-27 gave
  a mean Dice of 0.587 on one training-split case, under a different definition (mean
  over labels present in prediction or ground truth). One case is not a result; it shows
  that a full-volume, patient-level evaluation is needed before any claim about
  segmentation quality.
- **HD95 is a rough indicator.** It was computed on the crops of the first 8 validation
  scans every 15 epochs, and the logged value is a mean of cumulative means in which the
  first scan carries about a third of the weight. The six values (7.34, 6.92, 18.59,
  4.55, 2.80, 4.94 mm at epochs 15 to 90) are not monotonic.
- **Single runs.** One run per configuration, no repeated seeds, no variance estimate.
  Only the data split is seeded. The two full runs differ in augmentation, ROI and
  validation crop size at once, so the difference between them is not attributable to
  one factor.
- **No baseline.** No reference method such as nnU-Net was trained on the same split.
- **Post-processing not validated.** The rule that relabels enhancing tissue as NETC when
  a prediction has fewer than 200 ET voxels in total was never evaluated on this data.

## Model and training

- One architecture (SwinUNETR, `feature_size=48`), trained from scratch without
  pretrained weights. Hyperparameters were chosen by manual experimentation.
- The first epoch of every run trains at learning rate 0, because the warm-up starts at
  zero.
- `--resume_from` restores model and optimiser state only. The scheduler, early-stopping
  state, best-metric tracking and gradient scaler are not restored, and
  `training_history.csv` is rewritten (details in `TRAINING.md`). Neither recorded run
  was resumed.
- Configuration defaults have drifted since the logged runs (ROI, augmentation, wandb
  settings), and the data_aug3 run used working-tree code whose settings were committed
  three days later. The terminal logs record the configuration actually used.

## Reproducibility

- Trained weights are withheld pending clarification of the BraTS redistribution terms,
  and no BraTS data is distributed. Reproducing anything requires BraTS 2024 GLI from
  Synapse under its data use agreement, and then yields a new model, not the recorded
  checkpoint.
- Both recorded runs used a single NVIDIA H100 80 GB server that is no longer available
  to the author; the GPU model is in the logs. The package versions of that environment were not recorded. `requirements.txt`
  files give version bounds, so a fresh install resolves newer versions than those the
  code was run with.
- Training was not re-run during release preparation. The fixes of 2026-11-27 were
  checked with synthetic data and with inference on four cases on a laptop (Apple MPS).
  The model was not otherwise re-run.

## DICOM and PACS

- MR intensities are rescaled to 12 bits per series, so pixel values are for display and
  are not quantitative.
- Patient and study metadata are synthetic. PatientID is the BraTS case ID and StudyDate
  is the time of conversion.
- The SNOMED CT codes for the four BraTS classes are approximations.
- Orientation handling uses the nearest anatomical axis of each affine, without
  resampling. Oblique volumes keep their direction cosines but are not resampled to a
  standard grid.
- The converter is not a conformance-tested DICOM implementation. It was checked for
  geometry with `tools/check_geometry.py`, and converted cases were viewed in OHIF in
  the 2D layout, including one case with its ground-truth SEG and its model-prediction
  SEG listed as separate series. OHIF's MPR and 3D layouts were opened but their
  rendering was not confirmed after the 2026-11-27 changes.
- The demonstration set (`make demo`) loads ten cases with ground truth; only two of
  them have a model prediction, because the model was not re-run for the others. Model
  predictions are otherwise shown for the official validation cases, using the masks
  predicted in 2025 after the orientation correction described in `HISTORY.md`; those
  cases have no ground truth to compare against.
- Orthanc and the API have no authentication. They are bound to localhost; this is a
  local research setup, not a hardened deployment.

## Custom viewer

- Axial view only, one mask per study, no ground-truth versus prediction comparison. The
  canvas ignores voxel spacing.
- Known upload issues: a second upload for the same patient ID overwrites the stored
  files while the earlier study record remains; an upload that fails part-way can leave
  files behind; an uncompressed `.nii` upload is expected to fail, because the file is
  stored under a `.nii.gz` name (confirmed at the nibabel level, the upload route itself
  was not exercised: UNVERIFIED end to end).
- The 1,675 orientation checks run on 2026-11-27 are not in the repository as a test
  suite.

## Cloud

The GCS and Vertex AI training code and the Cloud Run files on the side branches are
unverified. There is no record of a completed Vertex AI run, the Vertex image is based on
a torch version too old for the current requirements, and the Cloud Run deployment
cannot be verified from this repository (see `GCP_DEPLOYMENT.md`).

## What was verified on 2026-11-27

So that the list above is not mistaken for the opposite claim, these points were checked
during release preparation (details and evidence under "Corrections" in `HISTORY.md`):

- Prediction masks written by the current `code/inference.py` are on the voxel grid and
  in the orientation of the input scan (round trip for five stored orientations; one
  real case against ground truth).
- DICOM MR and DICOM SEG positions and values agree voxel for voxel with the NIfTI files,
  for synthetic volumes in five stored orientations, each also oblique, and for one real
  case. `make check` repeats the synthetic part without data.
- Ground truth and model output are written as separate, differently labelled SEG series.
- The custom viewer's slice orientation and edge letters follow each volume's affine
  (synthetic checks, and one real case viewed in a browser with its ground truth).
- `make report` reproduces the result tables from the tracked logs, and the trimmed logs
  parse to the same values as the full logs in the Git history.

The training results themselves were not re-verified: they are the numbers recorded in
2025.
