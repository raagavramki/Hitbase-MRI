# Viewers: Orthanc PACS + OHIF, and the Custom React Viewer

Two independent ways to look at scans and masks:

1. **PACS route.** NIfTI is converted to DICOM MR series plus DICOM SEG, stored in
   Orthanc, and viewed in OHIF v3 (2D, MPR and 3D layouts) served by Orthanc's OHIF
   plugin.
2. **Custom viewer.** A React app reads NIfTI through the FastAPI backend and draws axial
   slices with a mask overlay. No DICOM is involved.

Both work without the trained model: they show scans with their ground-truth masks. Model
predictions appear in the PACS route when a predicted mask is present.

Research prototype for local use. It is not validated for clinical decision-making, has
no authentication, and its DICOM output is meant for visualisation only (see
[LIMITATIONS.md](LIMITATIONS.md)).

## Prerequisites

- macOS or Linux with `make`, `curl` and `lsof`
- Docker (Docker Desktop or OrbStack), for Orthanc
- Node.js 18 or newer, for the React viewer
- Python, in one of two ways:
  - [uv](https://github.com/astral-sh/uv) or any Python 3.10+ on the path. `make setup`
    then creates `.venv` with the API and tools packages, which is all the viewers need.
  - conda. `conda env create -f environment.yml` creates the `hitbase` environment
    (Python 3.12) with the training packages as well. This is needed only to run the
    model, for example in `make demo` with a checkpoint.

## Setup and start

```bash
# Option A: no conda environment active
make setup                      # creates .venv, installs frontend packages, pulls the Orthanc image

# Option B: conda
conda env create -f environment.yml
conda activate hitbase
make setup                      # adds API/tools packages to the active env, frontend, Orthanc image

make check                      # geometry self-test on synthetic volumes; needs no data
make start                      # Orthanc (Docker), API on :8000, viewer on :5173; logs in .run/
make status                     # which services answer
make stop                       # stops everything; Orthanc data stays in pacs-bridge/orthanc-db/
```

The scripts behind these targets are in `scripts/`. `scripts/python.sh` picks the
interpreter: `$PYTHON` if set, else the active conda environment, else `.venv`. The conda
`base` environment is refused on purpose. `make start` opens the custom viewer in the
browser (`NO_OPEN=1 make start` does not).

| Service | Address | Notes |
|---|---|---|
| Custom viewer (React dev server) | http://localhost:5173 | proxies `/api` to the API |
| API | http://localhost:8000 | patient picker at `/static/index.html`, interactive docs at `/docs` |
| OHIF v3 | http://localhost:8042/ohif/ | served by Orthanc |
| Orthanc Explorer 2 | http://localhost:8042/ui/app/ | browse and delete studies |
| VolView, Stone web viewer | http://localhost:8042/volview/index.html, `/stone-webviewer/index.html` | other viewers shipped in the Orthanc image |
| Orthanc DICOM | port 4242 | C-STORE |

Orthanc's ports are published on 127.0.0.1 only, and the API binds to 127.0.0.1 and
accepts browser requests only from localhost origins.

## Data

The repository contains no scans. Download BraTS 2024 GLI from Synapse under its data use
agreement and place it under `data/` at the repository root:

```
data/training_data1_v2/<case>/<case>-{t1n,t1c,t2w,t2f,seg}.nii.gz
data/training_data_additional/<case>/<case>-{t1n,t1c,t2w,t2f,seg}.nii.gz
data/validation_data/<case>/<case>-{t1n,t1c,t2w,t2f}.nii.gz          # no labels
```

A case is a folder such as `BraTS-GLI-00005-100`. Optional model predictions are read from
`predictions/masks/<case>_seg.nii.gz`, the layout that
`python code/inference.py --output_dir predictions` writes from the repository root.
Predictions must be on the voxel grid of the scan; masks written by the current
`code/inference.py` are.

Without BraTS data the services still start, `make check` runs, and NIfTI volumes of your
own can be uploaded in the custom viewer.

## 1. PACS route (Orthanc + OHIF)

### Load cases

**Demonstration set.** With the services running:

```bash
make demo                               # the ten cases in tools/demo_cases.txt
make demo CHECKPOINT=path/to/best_model.pth
```

`tools/demo.py` pushes each case to Orthanc with its ground truth and registers the four
MR volumes and the ground truth with the custom viewer. A prediction that already
exists under `predictions/masks/` is added to the PACS study as a second SEG series. By
default no model is run. Only when `CHECKPOINT=` is given (the weights are not
distributed) does it first run the model on cases without a prediction; that step is
meant for a GPU machine, since on a 24 GB Apple laptop one case took about 4.5 minutes
and memory use was high.

The ten cases are first-timepoint scans from ten patients. They were drawn from the 49
validation-split scans (38 patients) whose patient has no scan in the training split, by
farthest-point sampling over ground-truth features only (per-class volumes, class
presence, tumour centroid), starting from the most typical case. Model output was not
consulted. They illustrate the viewers and are not an evaluation set.

**Single case.**

```bash
make push CASE=BraTS-GLI-00528-101                          # MR + ground truth (+ prediction if present)
make push CASE=BraTS-GLI-02073-100 MASK=path/to/mask.nii.gz # explicit predicted mask
```

`tools/push_to_pacs.py` converts the case into `dicom_cache/<case>/`, replaces any study
of that case already in Orthanc, uploads, and prints the OHIF link. Nothing is written to
`data/`.

**Patient picker (BraTS DICOM Console).** `http://localhost:8000/static/index.html`
lists every case folder under the data directories, with a Training / Validation switch
(training cases have reference labels, the official validation cases do not), a search
box, and a column showing which masks exist for each case; cases with a prediction are
listed first. Select a case and click "Convert & Open in OHIF". The API
converts it on demand (about 4 s per case on the author's machine), uploads it and opens
OHIF on that study. Conversions are cached in `dicom_cache/` and regenerated when the
converter version or the prediction file has changed.

### View in OHIF

- `http://localhost:8042/ohif/` lists the studies in Orthanc. A study has four MR series
  (T1-weighted, T1-weighted with contrast, T2-weighted, FLAIR) and up to two SEG series.
- Ground truth and prediction are separate SEG series and are not loaded automatically
  together. Load each from the series list in the left panel:

  | | Ground truth | Model prediction |
  |---|---|---|
  | Series number | 1000 | 2000 |
  | Series description | SEG ground truth (BraTS 2024 reference annotation) | SEG model prediction (SwinUNETR, research use only) |
  | Segment labels | NETC (ground truth), ... | NETC (prediction), ... |

- MPR and 3D are OHIF layouts, chosen from the layout menu in the toolbar.
- Colours: NETC green, SNFH yellow, ET red, RC blue. Classes absent from a mask have no
  segment.

### Orientation convention (DICOM)

Every volume is reoriented to the closest RAS voxel order from its own affine and written
as standard axial slices (`axial_frames_and_geometry` in `api/dicom_converter.py`):

- pixel columns increase toward the patient's Left,
- pixel rows increase toward Posterior,
- slices are ordered Inferior to Superior,
- ImagePositionPatient and ImageOrientationPatient are in DICOM patient coordinates (LPS).

A viewer therefore shows the usual radiological layout: anterior at the top and the
patient's right on the left of the screen. For an oblique affine the nearest axes are
used and the direction cosines keep the obliquity; nothing is resampled.

### Conversion details

- One StudyInstanceUID and one FrameOfReferenceUID per case; series and instance UIDs are
  deterministic (SHA-256 of the case ID and position, digits only).
- MR intensities are rescaled per series to 12 bits. Pixel values are display values, not
  quantitative.
- One `highdicom` SEG object per mask source, with one binary segment per class present.
  The mask must have the grid, origin and orientation of the MR series, otherwise it is
  rejected and the MR series are loaded without it.
- The coded property types are the nearest SNOMED CT concepts and are approximations:
  NETC Necrosis, SNFH Edema, ET Neoplasm, RC Post-surgical anatomy. The BraTS class name
  is in the segment label.
- Patient and study attributes are synthetic: PatientID is the case ID, and StudyDate is
  the time of conversion.

## 2. Custom React viewer

Open `http://localhost:5173`.

- The sidebar lists patients from the SQLite database (`data/viewer_db/viewer.db`).
  `make demo` registers the demonstration cases; the upload dialog adds others (four
  modalities plus an optional mask). Use `.nii.gz` files: the dialog also offers `.nii`,
  but the API stores every upload under a `.nii.gz` name, which nibabel cannot read for
  an uncompressed file. Uploads are stored in `data/uploads/<patient id>/`, and a second
  upload for the same patient ID overwrites the files of the first.
- Slice navigation: mouse wheel, or the Up / W and Down / S keys. Left-drag changes
  window and level, drag with another button pans, `+` / `-` zoom, `0` resets zoom, `R`
  resets window and level, Esc resets the viewport.
- Overlay: Space toggles the mask, `1` to `4` toggle NETC, SNFH, ET and RC; opacity is
  set in the overlay panel. The panel shows the series description of the mask. The API
  takes it from the `segmentation_description` upload field, which `make demo` sets to
  "Ground truth (BraTS 2024 reference annotation)"; the upload dialog does not set it,
  so masks uploaded there are shown as "Tumor Segmentation" whatever their origin.
- Limits: axial view only, one mask per study, no ground-truth versus prediction
  comparison, no MPR or 3D, no model inference from the UI. The canvas shows one voxel
  per pixel and ignores voxel spacing, which is adequate for 1 mm isotropic BraTS data.

### Orientation convention (custom viewer)

The API orients every slice from the volume's own affine (`DISPLAY_AXCODES` in
`api/services/volume_service.py`) and sends the edge letters in the
`X-Slice-Orientation` response header; the frontend draws what it receives.

| Slice axis | Screen left / right | Screen top / bottom | Slice index increases |
|---|---|---|---|
| Axial | R / L | A / P | Inferior to Superior |
| Coronal | R / L | S / I | Posterior to Anterior |
| Sagittal | A / P | S / I | Right to Left |

The API serves all three axes; the UI uses the axial one. For an oblique affine the
nearest axis is used, without resampling.

### Viewer API (`api/routers/`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/patients`, `/api/patients/{id}` | list / get patients |
| GET | `/api/studies`, `/api/studies/{id}` | list / get studies |
| POST | `/api/upload`, `/api/upload/single` | upload NIfTI volumes |
| DELETE | `/api/studies/{id}`, `/api/patients/{id}` | delete |
| GET | `/api/volumes/{id}/metadata` | geometry and windowing; shape and spacing in display order [sagittal, coronal, axial] |
| GET | `/api/volumes/{id}/slice?axis=&index=` | one display-oriented slice as raw bytes |
| GET | `/api/volumes/{id}/data`, `/shape` | whole volume in file storage order; not used by the UI |
| GET | `/api/segmentations/{id}/colormap` | label names and colours |

PACS-route endpoints in `api/main.py`: `GET /health`, `GET /api/pacs/cases`,
`POST /api/request-study`, `GET /api/pacs/studies/{patient_id}`, `GET /api/cache/status`,
`DELETE /api/cache/{patient_id}`.

Viewer records store absolute file paths. Paths from another machine are re-anchored at
this project's `data/` folder when read (`resolve_volume_path` in
`api/services/volume_service.py`).

## Geometry check

```bash
make check
python tools/check_geometry.py --case-dir data/training_data1_v2/<case>   # also on a real case
```

`tools/check_geometry.py` writes synthetic volumes in five stored orientations (RAS, LAS,
LPS, PSR, ILA), each also with an 8 degree oblique affine, converts them with the
project's converter, and compares voxel by voxel: every DICOM MR pixel must lie at the
patient position given by the NIfTI affine and carry that voxel's value, and every SEG
pixel must lie on a voxel of that class. It also checks that a prediction in the model's
RAS order is written back in the voxel order of the reference scan; that part is skipped
when the training packages are not installed. No data is needed.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `conda 'base' is active` | Create and activate the project env, or `conda deactivate` and run `make setup` to use `.venv` |
| `API packages missing` or `Run 'make setup' first` | Run `make setup` with the same environment active that you use for `make start` |
| `Start Docker / OrbStack first` | Start Docker; `make start` starts OrbStack itself only if it is installed |
| A service "did not come up" | Read `.run/api.log` and `.run/frontend.log` (`make logs`) |
| Port 8000 or 5173 already in use | `make start` assumes the service is already running; run `make stop` or free the port |
| `Orthanc is not reachable` from `make push` / `make demo` | Run `make start` first |
| `Case ... not found under data/` | Place the BraTS folders as shown under "Data" |
| A study shows no SEG series | The case has no mask (official validation cases), or the mask grid does not match the scan; the reason is printed in `.run/api.log` or by `make push` |
| Old or mirrored content in OHIF | The study was pushed before 2026-11-27. Push the case again: the study is replaced. `python pacs-bridge/reset_orthanc.py` empties Orthanc completely |
| Prediction mirrored left-right | The mask was written before the fix of 2026-11-27 (see "Corrections" in `HISTORY.md`); run inference again |
| Orthanc data lost | Studies live in `pacs-bridge/orthanc-db/`; deleting that folder empties the PACS |
