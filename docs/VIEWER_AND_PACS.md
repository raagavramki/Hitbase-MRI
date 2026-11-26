# Viewers: Orthanc PACS + OHIF, and the Custom React Viewer

Consolidated from `VIEWER_QUICKSTART.md`, `INTEGRATION_SUMMARY.md`, `api/README.md`,
`frontend/README.md`, `frontend/QUICKSTART.md`, the `frontend/PHASE_4*` notes,
`PORT_CONFIGURATION_FIXED.md`, `DICOM_UID_FIX.md`, `CONVERSION_FIX_STEPS.md`,
`FIXES_APPLIED.md` and Part II of `documentation.md`.

Two independent ways to look at scans and masks:

1. **PACS route**: NIfTI is converted to DICOM MR series plus DICOM SEG, stored in Orthanc,
   and viewed in OHIF v3 (2D, MPR and 3D) served by Orthanc's OHIF plugin.
2. **Custom viewer**: a React app reads NIfTI directly through the FastAPI backend and draws
   axial slices with a mask overlay. No DICOM involved.

## Ports

| Service | Port | Notes |
|---|---|---|
| Orthanc REST + DICOMweb + built-in viewers | 8042 | `/ohif/`, `/volview/index.html`, `/stone-webviewer/index.html`, `/ui/app/` |
| Orthanc DICOM C-STORE | 4242 | |
| nginx CORS proxy to Orthanc | 8080 | DICOMweb with CORS headers for external viewers |
| FastAPI backend | 8000 | patient picker at `/static/index.html`, viewer API at `/api/...` |
| React dev server | 5173 | proxies `/api` to 8000 |

## Setup (macOS / Linux)

Requirements: Docker (OrbStack or Docker Desktop), Node.js, and a conda env or uv.

```bash
conda activate hitbase   # the scripts use the active conda env (never base)
make setup     # api/tools requirements into that env (or a uv .venv), frontend npm ci, docker pull
make start     # Orthanc + nginx (docker), API on :8000, viewer on :5173; logs in .run/
make status    # health check of every service
make stop      # stops everything; Orthanc data stays in pacs-bridge/orthanc-db/
```

The scripts behind these targets are in `scripts/`; `scripts/python.sh` picks the
interpreter (`$PYTHON`, else the active conda env, else `.venv`). The API runs on the
original stack (Python 3.11, numpy 1.x, pydicom 2.4) and on newer ones (Python 3.12,
numpy 2, pydicom 3, highdicom 0.27); the DICOM output is identical on both.

Viewer records store absolute file paths. Paths from another machine (for example the
Windows paths in the original `viewer.db`) are re-anchored at this project's `data/`
folder when read (`resolve_volume_path` in `api/services/volume_service.py`).

## 1. PACS route (Orthanc + OHIF)

### Load a scan

With `make start` running, open `http://localhost:8000/static/index.html`, pick a patient, and click
"Load Study in OHIF". The API converts the scan (4 MR series + one SEG per present
class), caches the DICOM in `dicom_cache/<patient_id>/`, uploads to Orthanc and opens
`http://localhost:8042/ohif/viewer?StudyInstanceUIDs=<uid>`.

From the command line (also works for predicted masks):

```bash
make push CASE=BraTS-GLI-00528-101                 # ground-truth mask
make push CASE=BraTS-GLI-02073-100 MASK=code/inference/data_aug3_inference_outputs/masks/BraTS-GLI-02073-100_seg.nii.gz
```

`tools/push_to_pacs.py` symlinks the MR files and the mask into `dicom_cache/_staging/`
(nothing is written to `data/`), converts, uploads and prints the OHIF link. A case is
one study in Orthanc, so its ground truth and a prediction cannot both be loaded at once:
delete the study in Orthanc before switching.

### View

- **OHIF v3 (recommended):** `http://localhost:8042/ohif/` lists the studies in Orthanc.
  Open a study, load the SEG to overlay it, and use the layout menu for MPR or the 3D
  layouts (Cornerstone3D).
- **VolView:** `http://localhost:8042/volview/index.html` for 3D volume rendering of a series.
- **Orthanc Explorer 2:** `http://localhost:8042/ui/app/` to browse and delete studies.

Orthanc stores its database in `pacs-bridge/orthanc-db/` (`StorageDirectory` in
`orthanc.json`), so studies survive container restarts. The earlier standalone OHIF
container on port 3010 was the legacy OHIF v2 image, which ignored `ohif-config.js`; it was
removed from `docker-compose.yml` in favour of Orthanc's built-in OHIF v3. `ohif-config.js`
is no longer used.

### DICOM conversion details (`api/dicom_converter.py`)

- Geometry from the NIfTI affine: `PixelSpacing`, `SliceThickness`,
  `ImageOrientationPatient`, `ImagePositionPatient` per slice.
- Deterministic StudyInstanceUID, SeriesInstanceUID and FrameOfReferenceUID per scan
  (SHA-256 of the patient id, digits only - letters are invalid in DICOM UIDs).
- One `highdicom` binary SEG per class: NETC (1, green), SNFH (2, yellow), ET (3, red),
  RC (4, blue). Empty classes are skipped.
- SOPInstanceUIDs are deterministic too, so re-uploading the same scan does not create
  duplicates. Orthanc keeps the first copy of an instance: to replace a scan's content
  (for example a different mask), delete the study first (Orthanc Explorer 2 or
  `pacs-bridge/reset_orthanc.py`).

### Fixes applied historically

| Problem | Fix |
|---|---|
| `FileDataset(filename=...)` TypeError | positional arguments for pydicom `FileDataset` |
| Upload rejected: "Invalid value for VR UI" | digit-only UID suffixes |
| StudyID / SeriesDescription too long | truncate to 16 / 64 characters |
| OHIF on 3000 vs 3010 in different files | standalone OHIF removed; Orthanc's built-in OHIF on 8042 |
| Browser CORS errors to Orthanc | nginx proxy on 8080 |
| SEG creation failing on multi-class masks | one binary SEG per class |
| SEG silently missing on fresh installs | `numpy<2.0` pin (highdicom 0.22 uses `np.float_`) |
| Duplicate instances on re-upload | deterministic SOPInstanceUIDs |
| Orthanc data lost on container recreate | `StorageDirectory` set to the mounted `orthanc-db/` |
| ET and NETC swapped in viewers | label mapping corrected to 1 NETC, 2 SNFH, 3 ET, 4 RC |

## 2. Custom React viewer

```bash
cd api && ../.venv/bin/python main.py             # backend on :8000
cd frontend && npm install && npm run dev         # http://localhost:5173
```

- Patients and studies come from SQLite (`data/viewer_db/viewer.db`); NIfTI uploads go to
  `data/uploads/`.
- Features: patient sidebar, NIfTI upload (4 modalities + optional mask), axial slice
  viewer, window/level, slice navigation, per-label overlay toggles and opacity,
  keyboard shortcuts.
- Limitations: axial only, no MPR or 3D (`@cornerstonejs/*` is installed but unused), no
  model inference from the UI.

### Viewer API (`api/routers/`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/patients`, `/api/patients/{id}` | list / get patients |
| GET | `/api/studies`, `/api/studies/{id}` | list / get studies |
| POST | `/api/upload`, `/api/upload/single` | upload NIfTI volumes |
| DELETE | `/api/studies/{id}`, `/api/patients/{id}` | delete |
| GET | `/api/volumes/{id}/metadata`, `/shape` | volume geometry |
| GET | `/api/volumes/{id}/slice`, `/data` | slice / full volume bytes |
| GET | `/api/segmentations/{id}/colormap` | label names and colours |

PACS-route endpoints in `api/main.py`: `GET /health`, `GET /api/patients` (scans on disk),
`POST /api/request-study`, `GET /api/studies/{patient_id}`, `GET /api/cache/status`,
`DELETE /api/cache/{patient_id}`.

Note: `/api/patients` is defined both in `api/main.py` (line 196) and in the metadata
router. The router is included first (`api/main.py:69-70`), so FastAPI serves the router's
handler and the older one in `main.py` is unreachable.
