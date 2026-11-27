# Hitbase-MRI

3D brain tumour segmentation on post-treatment glioma MRI, from model training to viewing
the results in a PACS. A SwinUNETR model, trained from scratch on BraTS 2024, segments four
tumour sub-regions from four MR sequences. Scans and masks are converted to DICOM and
DICOM SEG, stored in an Orthanc PACS and reviewed in OHIF (2D, multi-planar and 3D). A
smaller React + FastAPI viewer shows scans and masks directly from NIfTI.

This is a research prototype. It has not been validated for clinical decision-making and
must not be used for diagnosis or treatment.

![Patient console listing the local BraTS cases, with mask availability per case](docs/img/console.png)

*Patient console: every local case with its available masks. Selecting one converts it to
DICOM and opens it in OHIF.*

![OHIF viewer with the four MR sequences of one case, the segmentation overlaid on each, and the segment list in the side panel](docs/img/ohif_segmentation.png)

*OHIF with the four MR sequences of one BraTS 2024 case and its reference segmentation
loaded as DICOM SEG. The panel on the right lists the four classes (NETC, SNFH, ET, RC)
and toggles each one. Scan data: BraTS 2024 (Synapse syn53708249), CC BY-NC 4.0.*

## Timeline

| When | What |
|---|---|
| Oct 2025 | Data exploration, first 3D U-Net smoke test |
| Nov 2025 | Training pipeline, baseline and augmented SwinUNETR runs, inference, Orthanc + OHIF bridge |
| Nov to Dec 2025 | Cloud deployment experiments and the patient console (side branches) |
| Jan 2026 | Custom React + FastAPI viewer |
| Nov 2026 | Consolidation, correctness audit and documentation for this public release |

The commit history carries the original dates. The model, the experiments and the
integration work date from October 2025 to January 2026; the November 2026 commits are
clean-up, corrections and documentation, listed separately in
[docs/HISTORY.md](docs/HISTORY.md). The tag `v0-development-2026-01` marks the last
commit of the original development period.

## What I set out to do

1. Train a 3D segmentation model on the BraTS 2024 post-treatment glioma data and
   understand, by running the experiments myself, which training choices matter.
2. Learn how a model's output reaches a radiology workflow: what a PACS and DICOM SEG
   are, and what it takes for a predicted mask to line up with its scan in a standard
   viewer.

## My contributions and use of AI assistance

I led the model training and ran every experiment myself. I changed the model
configuration and size, the learning rate and schedule, the augmentation and the ROI
size, and tracked what each change did to validation Dice. The pipeline also had to be
adapted to the server it ran on: I reworked the data-loading configuration and worker
counts after hitting file-handle limits and container crashes. What worked and what did
not is written up in [docs/HISTORY.md](docs/HISTORY.md). In this part I used AI assistance
mainly for debugging and for experiment boilerplate.

The PACS integration was the part I was learning as I went. I used AI assistance to
scaffold the Orthanc integration and the bridge between the segmentation pipeline and the
viewer. To get predicted masks to overlay their scans I read about medical image
coordinate systems and alignment, and changed parts of the implementation based on that.

The November 2026 clean-up, correctness audit and preparation of this public version
were AI-assisted. The audit found and fixed two orientation errors my earlier work had
missed: saved masks were mirrored left-right, and the DICOM geometry tags did not
describe the pixels. It also added the numerical check in `tools/check_geometry.py`.
These fixes are listed with dates under "Corrections" in
[docs/HISTORY.md](docs/HISTORY.md). The 2025 training results are unchanged.

## Architecture

```mermaid
flowchart LR
    A[BraTS NIfTI<br/>t1n t1c t2w t2f] --> B[SwinUNETR<br/>MONAI, code/]
    B --> C[Predicted mask<br/>NIfTI, labels 1-4]
    A --> D[NIfTI to DICOM<br/>api/dicom_converter.py]
    L[Reference labels<br/>NIfTI] --> D
    C --> D
    D -->|4 MR series +<br/>SEG ground truth +<br/>SEG prediction| E[(Orthanc PACS<br/>DICOMweb)]
    E --> F[OHIF v3<br/>2D / MPR / 3D]
    A --> G[FastAPI + SQLite<br/>api/routers]
    L --> G
    G --> H[React viewer<br/>axial slices + overlay]
```

- Model (`code/`): MONAI SwinUNETR, 4 input channels, 5 output classes,
  `feature_size=48` (62.2 M parameters), no pretrained weights. Dice + cross-entropy
  loss, AdamW, cosine schedule with warm-up, mixed precision, sliding-window inference.
  Details in [docs/MODEL.md](docs/MODEL.md) and [docs/TRAINING.md](docs/TRAINING.md).
- DICOM bridge (`api/dicom_converter.py`): each volume is reoriented from its own
  affine and written as standard axial DICOM in patient (LPS) coordinates. Ground truth
  and model output become two separate DICOM SEG series with different descriptions,
  segment labels and algorithm type, so they cannot be mistaken for each other.
- Viewers: OHIF, served by Orthanc, for MPR and 3D, and a custom React viewer for quick
  axial review with per-class overlay toggles. A patient console lists every case under
  `data/` and converts it on demand.

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/val_dice_dark.png">
  <img alt="Validation Dice per epoch for base run 1, base run 2 and data_aug3" src="docs/img/val_dice_light.png">
</picture>

| Run | Setup | Epochs (early stop) | Best validation Dice |
|---|---|---|---|
| base_run2 | light augmentation, 96-cubed ROI | 107 | 0.6597 (epoch 82) |
| data_aug3 | + noise / smoothing / contrast, 128-cubed ROI | 99 | 0.7775 (epoch 74) |

These are the numbers recorded in the 2025 training logs kept in this repository
(`code/outputs/`); `make report` rebuilds the tables and figures from them.

How to read them:

- The data are 1,621 labelled scans, split per scan into 1,296 for training and 325 for
  validation (seed 42).
- Dice is computed on one random ROI crop per validation scan and averaged over the
  BraTS 2024 labels (NETC, SNFH, ET, RC) that are present in that crop's reference mask.
  It is not the official BraTS region-wise or lesion-wise score and cannot be compared
  with challenge leaderboards.
- The split is per scan, so patients overlap: 276 of the 325 validation scans (85%) come
  from patients who also have a scan in training, and the numbers are optimistic for
  unseen patients. There is no separate labelled test set.
- The two runs differ in more than augmentation (ROI size and validation crop size
  changed too), so the gain cannot be attributed to one factor.
- HD95 for data_aug3 was logged every 15 epochs on 8 validation crops: 7.34, 6.92,
  18.59, 4.55, 2.80 and 4.94 mm at epochs 15 to 90. With so few crops, and the way the
  running mean is formed, it is a rough trend indicator only.

Tables, the split audit and exact metric definitions are in
[docs/results/RESULTS.md](docs/results/RESULTS.md).

## Limitations

The full record is in [docs/LIMITATIONS.md](docs/LIMITATIONS.md). The main points:

- No patient-level split, no held-out test set, and no official BraTS metrics; one run
  per configuration, so no estimate of run-to-run variance; no baseline such as nnU-Net
  trained on the same split.
- Trained weights and data are not distributed (see below), so the training results
  cannot be re-run from this repository alone.
- The DICOM output is for visualisation. Intensities are rescaled per series, the SNOMED
  codes for the BraTS classes are approximations, and Orthanc runs without
  authentication, bound to localhost.
- The custom viewer is axial-only and shows one mask per study.
- After the November 2026 fixes, OHIF was re-inspected in the 2D layout (including
  ground truth and prediction as separate series); MPR and 3D rendering was not
  re-confirmed.
- The cloud deployment files under `deploy/gcp/` are not verified in their current state.

## What I learned

Data loading was the first bottleneck. On the training server, caching the dataset ran
out of file handles and pinned memory crashed the container, and getting a stable,
reasonably fast configuration took more iterations than the model code did.

Stronger augmentation with a larger ROI gave the largest gain I measured, but I changed
several things between the two runs. I would now change one factor at a time and repeat
runs with different seeds.

I underestimated the evaluation setup. A per-scan split on longitudinal data leaks
patients between training and validation, and Dice on random crops is a different
quantity from the benchmark metric. A patient-level split and full-volume BraTS metrics
are the first things I would redo.

I also learned that an orientation error can go unnoticed for a long time. NIfTI and
DICOM use different patient coordinate conventions, and while the scan and the mask were
wrong in the same way the overlay looked right. The problem showed up when the DICOM
positions were compared numerically against the affine, and that check is now in the
repository.

## Data and model weights

This project uses the BraTS 2024 adult glioma post-treatment dataset
(BraTS-GLI), obtained through [Synapse](https://www.synapse.org/Synapse:syn53708249)
under its post-challenge terms. The data is licensed CC BY-NC 4.0: non-commercial use,
with attribution. The dataset itself is not included in this repository or its history;
the one screenshot above that shows scan slices is reproduced under that licence. To
obtain the data, create a Synapse account,
register for the BraTS 2024 challenge and accept its terms, then download the BraTS-GLI
training and validation sets and place them as follows:

```
data/training_data1_v2/<case>/<case>-{t1n,t1c,t2w,t2f,seg}.nii.gz
data/training_data_additional/<case>/...
data/validation_data/<case>/<case>-{t1n,t1c,t2w,t2f}.nii.gz      # no labels
```

Data used in this project were obtained as part of the Brain Tumor Segmentation (BraTS)
Challenge project through Synapse ID: syn53708249. The citations the terms require are
de Verdier et al., *The 2024 Brain Tumor Segmentation (BraTS) Challenge: Glioma
Segmentation on Post-treatment MRI* ([arXiv:2405.18368](https://arxiv.org/abs/2405.18368)),
and Karargyris et al., *Federated benchmarking of medical artificial intelligence with
MedPerf*, Nature Machine Intelligence 5:799-810 (2023),
[doi:10.1038/s42256-023-00652-2](https://doi.org/10.1038/s42256-023-00652-2). Earlier
BraTS references: Baid et al., 2021 (arXiv:2107.02314); Menze et al., *IEEE TMI* 2015;
Bakas et al., *Scientific Data* 2017.

Trained checkpoints are not distributed with this repository. They were trained on
CC BY-NC data, so any use of them is non-commercial as well. If you want to reproduce
the work or discuss access for research, contact me through my GitHub profile.

Nothing in the setup below needs the weights. Without them the viewers show scans with
their reference labels, plus any predicted masks already present under
`predictions/masks/`. No command runs the model unless a checkpoint is passed
explicitly.

## Run the viewers (macOS / Linux)

Requirements: Docker (Docker Desktop or OrbStack), Node.js 18+, and either
[uv](https://github.com/astral-sh/uv) or conda.

```bash
git clone <this repository> && cd Hitbase-MRI

# Python environment, one of:
make setup                               # no conda env active: creates .venv (API + tools only)
# or
conda env create -f environment.yml      # full environment, including training packages
conda activate hitbase && make setup

make check     # geometry self-test on synthetic volumes; needs no data
make start     # Orthanc + OHIF, API, React viewer; opens http://localhost:5173
make demo      # load the 10 demonstration cases (needs the BraTS data under data/)
make status    # which services are up
make stop
```

| What | Where |
|---|---|
| Custom viewer (React) | http://localhost:5173 |
| Patient console: all cases, opens the chosen one in OHIF | http://localhost:8000/static/index.html |
| OHIF v3: 2D, MPR and 3D | http://localhost:8042/ohif/ |
| Orthanc admin | http://localhost:8042/ui/app/ |

Without BraTS data you can still run `make check` and `make report`, start the services,
and upload your own NIfTI volumes in the custom viewer. `make push CASE=<case id>
[MASK=<predicted mask>]` loads a single case into the PACS. Details and troubleshooting:
[docs/VIEWER_AND_PACS.md](docs/VIEWER_AND_PACS.md).

## Train and run inference (GPU machine)

```bash
conda env create -f environment.yml && conda activate hitbase
cd code && ./run.sh my_experiment                  # logs to W&B only if wandb is installed
python inference.py --checkpoint outputs/my_experiment/checkpoints/best_model.pth \
  --data_dir ../data/validation_data --output_dir ../predictions
```

Predictions are written to `predictions/masks/<case>_seg.nii.gz` on the voxel grid of the
input scan; the picker and `make push` pick them up from there. See
[docs/TRAINING.md](docs/TRAINING.md).

## Labels

| Value | Region | Colour |
|---|---|---|
| 1 | NETC: non-enhancing tumour core | green |
| 2 | SNFH: surrounding non-enhancing FLAIR hyperintensity | yellow |
| 3 | ET: enhancing tissue | red |
| 4 | RC: resection cavity | blue |

## Repository layout

```
code/          training, inference, metrics (SwinUNETR, MONAI); training logs in code/outputs/
api/           FastAPI: NIfTI-to-DICOM converter, Orthanc client, viewer API, SQLite models
frontend/      React + Vite viewer
pacs-bridge/   docker-compose for Orthanc with its built-in OHIF v3
scripts/       setup / start / stop / status, used by the Makefile
tools/         results report, geometry check, PACS upload, demo loader (CPU only)
deploy/gcp/    optional Vertex AI training image and deployment script (unverified)
docs/          history, model, training, results, viewers, limitations
```

Branches other than `main` (`viewer`, `frontend`, `gcp-deploy`, `gcp-deploy-all`, `list`,
`inference`) and the two `archive/*` tags are kept as a record of earlier development and
are not maintained.

## Documentation

- [docs/HISTORY.md](docs/HISTORY.md): what was built and when, results, what worked and what did not, corrections
- [docs/LIMITATIONS.md](docs/LIMITATIONS.md): what is and is not verified
- [docs/MODEL.md](docs/MODEL.md): SwinUNETR architecture and training configuration
- [docs/TRAINING.md](docs/TRAINING.md): training and inference
- [docs/results/RESULTS.md](docs/results/RESULTS.md): result tables, metric definitions, split audit
- [docs/VIEWER_AND_PACS.md](docs/VIEWER_AND_PACS.md): Orthanc, OHIF, the custom viewer and the demo
- [docs/GCP_DEPLOYMENT.md](docs/GCP_DEPLOYMENT.md): optional cloud files

## Licence and acknowledgements

The source code in this repository is released under the [MIT License](LICENSE). The
licence covers the code only. It does not extend to the BraTS data, to masks or images
derived from it, or to model weights trained on it.

This project builds on open-source software that keeps its own licences:
[MONAI](https://monai.io) and its SwinUNETR implementation (Apache-2.0; Hatamizadeh et
al., *Swin UNETR*, arXiv:2201.01266), PyTorch (BSD-3-Clause), nibabel, pydicom and
highdicom (MIT), FastAPI (MIT), React (MIT), [OHIF](https://ohif.org) (MIT) and
[Orthanc](https://www.orthanc-server.com) (GPL-3.0; used as an unmodified Docker image
and not redistributed here). No third-party source code is copied into this repository.
