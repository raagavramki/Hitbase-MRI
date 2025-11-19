# BraTS DICOM Bridge API

Fast, barebones API for converting BraTS NIfTI data to DICOM and visualizing segmentations in OHIF viewer.

## Quick Start

### 1. Start Orthanc + OHIF

```bash
cd ../pacs-bridge
docker-compose up -d
```

This starts:
- **Orthanc PACS** at http://localhost:8042
- **OHIF Viewer** at http://localhost:3000

### 2. Install API Dependencies

```bash
cd ../api
pip install -r requirements.txt
```

### 3. Start FastAPI Server

```bash
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Or simply:

```bash
python main.py
```

### 4. Open Patient Selector

Open in browser: http://localhost:8000/static/index.html

## How It Works

### Workflow

1. **Select Patient**: Choose from dropdown (searches all data directories)
2. **Click "Load Study in OHIF"**: Triggers conversion pipeline
3. **Automatic Processing**:
   - Checks if DICOM already exists in cache
   - If not cached: Converts NIfTI (4 modalities + segmentation) → DICOM
   - Uploads to Orthanc PACS
   - Opens OHIF viewer with study
4. **View in OHIF**:
   - See all 4 MR modalities (T1, T1c, T2, FLAIR)
   - Toggle segmentation overlay
   - Individual segment visibility:
     - **ET** (Enhancing Tumor) - Red
     - **SNFH** (FLAIR Hyperintensity) - Yellow
     - **NETC** (Non-Enhancing Tumor Core) - Green
     - **RC** (Resection Cavity) - Blue

### Caching

First conversion for a patient takes ~30-60 seconds. Subsequent requests are instant (uses cached DICOM).

Cache location: `Hitbase-MRI/dicom_cache/{patient_id}/`

## API Endpoints

### `GET /api/patients`
List all available patients from data directories.

**Response:**
```json
{
  "count": 150,
  "patients": ["BraTS-GLI-00005-100", "BraTS-GLI-00005-101", ...]
}
```

### `POST /api/request-study`
Convert patient data to DICOM and upload to Orthanc.

**Request:**
```json
{
  "patient_id": "BraTS-GLI-00005-100"
}
```

**Response:**
```json
{
  "patient_id": "BraTS-GLI-00005-100",
  "study_uid": "1.2.826.0.1.3680043.8.498.abc123...",
  "dicom_dir": "C:/path/to/dicom_cache/BraTS-GLI-00005-100",
  "series_count": 5,
  "has_segmentation": true,
  "cached": false,
  "orthanc_url": "http://localhost:8042"
}
```

### `GET /api/cache/status`
Check cache statistics.

**Response:**
```json
{
  "cache_exists": true,
  "cached_patients": 12,
  "cache_dir": "C:/path/to/dicom_cache",
  "patients": ["BraTS-GLI-00005-100", ...]
}
```

### `DELETE /api/cache/{patient_id}`
Clear cached DICOM for a patient (useful for testing).

### `GET /health`
API and Orthanc health check.

## Configuration

Edit `main.py` to modify paths:

```python
CONFIG = {
    "data_dirs": [
        "Hitbase-MRI/data/training_data1_v2",
        "Hitbase-MRI/data/training_data_additional",
        "Hitbase-MRI/data/validation_data"
    ],
    "cache_dir": "Hitbase-MRI/dicom_cache",
    "orthanc_url": "http://localhost:8042",
    "model_checkpoint": "Hitbase-MRI/code/checkpoints/base_run2/best_model.pth"
}
```

## Architecture

### Files

- **`dicom_converter.py`** - Core NIfTI → DICOM conversion
  - `nifti_to_dicom_series()` - Convert MR modalities
  - `create_dicom_seg()` - Convert segmentation with colors
  - `convert_patient_to_dicom()` - Main orchestrator

- **`orthanc_client.py`** - Orthanc PACS interaction
  - `upload_dicom_directory()` - Upload files
  - `study_exists()` - Check cache

- **`main.py`** - FastAPI backend with caching logic

- **`static/index.html`** - Patient selector UI

### Data Flow

```
NIfTI Files (4 modalities + seg)
    ↓
dicom_converter.py
    ↓
DICOM Files (4 MR series + 1 SEG)
    ↓
Cache (dicom_cache/{patient_id}/)
    ↓
orthanc_client.py
    ↓
Orthanc PACS (DICOMweb)
    ↓
OHIF Viewer
```

## Troubleshooting

### Orthanc not connecting
```bash
# Check if Orthanc is running
curl http://localhost:8042/system

# Restart Orthanc
cd pacs-bridge
docker-compose restart orthanc
```

### OHIF not showing studies
1. Check Orthanc has the study: http://localhost:8042/app/explorer.html
2. Verify DICOMweb is enabled in `orthanc.json`
3. Check browser console for CORS errors

### Conversion errors
- Verify patient directory structure matches: `{patient_id}/{patient_id}-{modality}.nii.gz`
- Check all 4 modalities exist: t1n, t1c, t2w, t2f
- Ensure segmentation exists: `{patient_id}-seg.nii.gz`

### Cache issues
Clear cache for patient:
```bash
curl -X DELETE http://localhost:8000/api/cache/BraTS-GLI-00005-100
```

Or manually delete:
```bash
rm -rf Hitbase-MRI/dicom_cache/BraTS-GLI-00005-100
```

## Development

### Run in development mode
```bash
uvicorn main:app --reload --port 8000
```

### API Documentation
Auto-generated docs: http://localhost:8000/docs

### Test single patient conversion
```python
from dicom_converter import convert_patient_to_dicom

result = convert_patient_to_dicom(
    patient_id="BraTS-GLI-00005-100",
    data_dirs=["../data/training_data1_v2"],
    output_cache_dir="../dicom_cache"
)
print(result)
```

## Performance

- **First conversion**: ~30-60 seconds per patient
- **Cached requests**: <1 second
- **DICOM upload**: ~5-10 seconds (depends on series size)
- **Memory**: ~2-4 GB during conversion (depends on image size)

## Next Steps

- Add inference integration (run model on-demand)
- Per-region metrics (Dice, HD95 for ET, WT, TC, RC)
- Batch conversion script
- Deploy to cloud (GCP)
