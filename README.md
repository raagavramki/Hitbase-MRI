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

## Quickstart (macOS / Linux)

Data: download BraTS 2024 GLI from Synapse (data use agreement required) into
`data/training_data1_v2/`, `data/training_data_additional/`, `data/validation_data/`.

Model weights: `best_model.pth` (data_aug3, 754 MB) - <!-- link to release asset -->.

### Train and infer

```bash
cd code
./run.sh my_experiment
python inference.py --checkpoint <best_model.pth> \
  --data_dir ../data/validation_data --output_dir inference/my_run
```

### PACS + OHIF

```bash
python3.11 -m venv .venv && .venv/bin/pip install -r api/requirements.txt
(cd pacs-bridge && docker compose up -d)
(cd api && ../.venv/bin/uvicorn main:app --port 8000)   # patient picker: localhost:8000/static/index.html
# picking a patient converts it, uploads to Orthanc and opens OHIF v3 at localhost:8042/ohif/
```

### Custom viewer

```bash
(cd api && ../.venv/bin/uvicorn main:app --port 8000)
(cd frontend && npm ci && npm run dev)          # localhost:5173
```

## Repository layout

```
code/          training, inference, metrics (SwinUNETR, MONAI)
api/           FastAPI: NIfTI->DICOM converter, Orthanc client, viewer API, SQLite models
frontend/      React + Vite viewer
pacs-bridge/   docker-compose for Orthanc (with built-in OHIF v3) and an nginx CORS proxy
tools/         results report (CPU only, reads existing logs)
docs/          history, results, training, viewer/PACS and GCP guides
```

## Documentation

- [docs/HISTORY.md](docs/HISTORY.md) - what was built, results, what worked and what did not
- [docs/MODEL.md](docs/MODEL.md) - SwinUNETR architecture and training configuration
- [docs/TRAINING.md](docs/TRAINING.md) - training and inference
- [docs/VIEWER_AND_PACS.md](docs/VIEWER_AND_PACS.md) - Orthanc, OHIF and the custom viewer
- [docs/GCP_DEPLOYMENT.md](docs/GCP_DEPLOYMENT.md) - optional GCS / Vertex AI / Cloud Run

## Future directions

- Patient-level split and BraTS region metrics (WT / TC / ET Dice, HD95) on held-out patients.
- Fix the inference post-processing rule for the BraTS 2024 labels (see docs/HISTORY.md).
- Run inference and show MPR / 3D views from the custom viewer.
- Tumour grade classification and draft radiology reports from the segmentations.

## Acknowledgements

BraTS 2024 challenge data (Synapse); MONAI SwinUNETR (Hatamizadeh et al., 2022);
Orthanc; OHIF; highdicom.
