# Hitbase-MRI

Brain tumour segmentation on post-treatment glioma MRI, from training to a clinical-style
viewer. A SwinUNETR model trained on BraTS 2024 (1,621 labelled scans) segments four
tumour sub-regions from four MR sequences. Its masks are converted to standard DICOM SEG,
stored in an Orthanc PACS and reviewed in OHIF in 2D, multi-planar and 3D views. A
separate React + FastAPI viewer shows scans and masks directly from NIfTI with a patient
database.

<!-- docs/img/ohif-mpr-3d.png : OHIF MPR + 3D layout with SEG overlay -->
<!-- docs/img/react-viewer.png : custom viewer, patient sidebar + overlay -->

## Architecture

```mermaid
flowchart LR
    A[BraTS NIfTI<br/>t1n t1c t2w t2f] --> B[SwinUNETR<br/>MONAI, code/]
    B --> C[Predicted masks<br/>NIfTI labels 1-4]
    A --> D[NIfTI to DICOM<br/>api/dicom_converter.py]
    C --> D
    D -->|MR series + DICOM SEG| E[(Orthanc PACS<br/>DICOMweb)]
    E --> F[OHIF v3<br/>2D / MPR / 3D]
    A --> G[FastAPI<br/>api/routers + SQLite]
    C --> G
    G --> H[React viewer<br/>frontend/]
```

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/val_dice_dark.png">
  <img alt="Validation Dice per epoch for base run 1, base run 2 and data_aug3" src="docs/img/val_dice_light.png">
</picture>

| Run | Setup | Epochs (early stop) | Best val Dice |
|---|---|---|---|
| base_run2 | light augmentation, 96-cubed ROI | 107 | 0.660 (epoch 82) |
| data_aug3 | + noise / smoothing / contrast, 128-cubed ROI | 99 | **0.778** (epoch 74) |

HD95 for data_aug3 (8 validation batches, every 15 epochs) fell from 7.34 mm at epoch 15
to 2.80 mm at epoch 75.

How to read these numbers: validation Dice is the mean over the four BraTS 2024 labels
(NETC, SNFH, ET, RC), measured on a random ROI crop of each of 325 validation scans, not
the official whole-tumour / tumour-core / enhancing-tissue regions. The split is per scan,
not per patient: 276 of the 325 validation scans (85%) come from patients who also have a
scan in training, so these numbers are optimistic for unseen patients. There is no
separate labelled test set. Tables, HD95 and the split audit are in
[docs/results/RESULTS.md](docs/results/RESULTS.md) (regenerate with
`python tools/report_results.py`); the full run history is in
[docs/HISTORY.md](docs/HISTORY.md).

## Labels

| Value | Region | Colour |
|---|---|---|
| 1 | NETC - non-enhancing tumour core | green |
| 2 | SNFH - surrounding non-enhancing FLAIR hyperintensity | yellow |
| 3 | ET - enhancing tissue | red |
| 4 | RC - resection cavity | blue |

## Run the viewers (macOS / Linux)

Needs Docker (OrbStack or Docker Desktop), Node.js, and a conda env (Python 3.11+) or
[uv](https://github.com/astral-sh/uv). The scripts use the active conda env; with no env
active they create `.venv` with uv. Conda `base` is refused on purpose.

```bash
conda activate hitbase                          # project env
make setup                                      # once: API packages, frontend packages, PACS images
make start                                      # PACS + API + viewer; opens localhost:5173
make push CASE=BraTS-GLI-00528-101              # load a scan + ground-truth mask into the PACS
make push CASE=BraTS-GLI-02073-100 \
  MASK=code/inference/data_aug3_inference_outputs/masks/BraTS-GLI-02073-100_seg.nii.gz
make status                                     # which services are up
make stop
```

| What | Where |
|---|---|
| Custom viewer (React) | http://localhost:5173 |
| Patient picker, opens OHIF | http://localhost:8000/static/index.html |
| OHIF v3: 2D, MPR and 3D | http://localhost:8042/ohif/ |
| Orthanc admin | http://localhost:8042/ui/app/ |

Data: BraTS 2024 GLI from Synapse (data use agreement required) in
`data/training_data1_v2/`, `data/training_data_additional/`, `data/validation_data/`.
Model weights (data_aug3, 754 MB) are tracked with Git LFS at
`code/checkpoints/data_aug3/best_model.pth` (`git lfs pull`).

## Train and infer (GPU machine)

```bash
pip install -r code/requirements.txt            # after installing PyTorch for your CUDA version
cd code && ./run.sh my_experiment
python inference.py --checkpoint checkpoints/data_aug3/best_model.pth \
  --data_dir ../data/validation_data --output_dir inference/my_run
```

## Repository layout

```
code/          training, inference, metrics (SwinUNETR, MONAI)
api/           FastAPI: NIfTI->DICOM converter, Orthanc client, viewer API, SQLite models
frontend/      React + Vite viewer
pacs-bridge/   docker-compose for Orthanc (with built-in OHIF v3) and an nginx CORS proxy
scripts/       setup / start / stop / status, used by the Makefile
tools/         results report and PACS upload (CPU only)
deploy/gcp/    optional Vertex AI training image and deployment script
docs/          history, model, results, training, viewer/PACS and GCP guides
```

## Documentation

- [docs/HISTORY.md](docs/HISTORY.md) - what was built, results, what worked and what did not
- [docs/MODEL.md](docs/MODEL.md) - SwinUNETR architecture and training configuration
- [docs/TRAINING.md](docs/TRAINING.md) - training and inference
- [docs/VIEWER_AND_PACS.md](docs/VIEWER_AND_PACS.md) - Orthanc, OHIF and the custom viewer
- [docs/GCP_DEPLOYMENT.md](docs/GCP_DEPLOYMENT.md) - optional GCS / Vertex AI / Cloud Run

## Future directions

- Patient-level split and BraTS region metrics (WT / TC / ET Dice, HD95) on held-out patients.
- Run inference and show MPR / 3D views from the custom viewer.
- Tumour grade classification and draft radiology reports from the segmentations.

## Acknowledgements

BraTS 2024 challenge data (Synapse); MONAI SwinUNETR (Hatamizadeh et al., 2022);
Orthanc; OHIF; highdicom.
