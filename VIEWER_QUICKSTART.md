# BraTS DICOM Viewer - Quick Start Guide

Complete guide to set up and use the BraTS NIfTI → DICOM → OHIF visualization pipeline.

## What This Does

Converts your BraTS brain tumor segmentation data (NIfTI format) to DICOM and displays it in a professional medical imaging viewer (OHIF) with color-coded segmentation overlays.

**Segments displayed:**
- **ET** (Enhancing Tumor) - Red
- **SNFH** (FLAIR Hyperintensity) - Yellow
- **NETC** (Non-Enhancing Tumor Core) - Green
- **RC** (Resection Cavity) - Blue

---

## Prerequisites

1. **Docker Desktop** - Must be installed and running
2. **Python 3.8+** - With pip
3. **BraTS Data** - Located in:
   - `Hitbase-MRI/data/training_data1_v2/`
   - `Hitbase-MRI/data/training_data_additional/`
   - `Hitbase-MRI/data/validation_data/`

---

## Installation (One-Time Setup)

### Option 1: Automated Setup (Windows)

Simply run:
```bash
setup_api.bat
```

This will:
- Install Python dependencies
- Create cache directory
- Pull Docker images (Orthanc + OHIF)

### Option 2: Manual Setup

```bash
# 1. Install Python dependencies
cd Hitbase-MRI/api
pip install -r requirements.txt

# 2. Create cache directory
cd ..
mkdir dicom_cache

# 3. Pull Docker images
cd pacs-bridge
docker-compose pull
```

---

## Usage

### Quick Start (Windows)

Run the startup script:
```bash
start_viewer.bat
```

This automatically:
1. Starts Orthanc PACS server
2. Starts OHIF viewer
3. Starts FastAPI backend
4. Opens patient selector in browser

### Manual Start

**Terminal 1: Start Docker services**
```bash
cd Hitbase-MRI/pacs-bridge
docker-compose up -d
```

**Terminal 2: Start FastAPI backend**
```bash
cd Hitbase-MRI/api
python main.py
```

**Browser: Open patient selector**
```
http://localhost:8000/static/index.html
```

---

## Workflow

### Step 1: Select Patient

1. Open http://localhost:8000/static/index.html
2. Browse or search for patient ID (e.g., `BraTS-GLI-00005-100`)
3. Click on patient to select

### Step 2: Load Study

1. Click **"Load Study in OHIF"** button
2. Wait for conversion (first time: ~30-60 seconds, cached: instant)
3. OHIF viewer opens automatically in new tab

### Step 3: View in OHIF

1. **Select Series**: Left panel shows all MR modalities (T1, T1c, T2, FLAIR)
2. **Toggle Segmentation**: Right panel has segmentation overlay controls
3. **Individual Segments**: Check/uncheck to show/hide specific tumor regions
4. **Navigate**:
   - Scroll: Change slice
   - Mouse drag: Pan
   - Right-click drag: Zoom
   - Middle-click drag: Window/level

---

## Key URLs

| Service | URL | Description |
|---------|-----|-------------|
| Patient Selector | http://localhost:8000/static/index.html | Select patients to view |
| OHIF Viewer | http://localhost:3010 | Medical imaging viewer |
| Orthanc Explorer | http://localhost:8042 | PACS server interface |
| API Docs | http://localhost:8000/docs | Interactive API documentation |

---

## Stopping Services

### Quick Stop (Windows)
```bash
stop_viewer.bat
```

### Manual Stop
```bash
# Stop Docker containers
cd Hitbase-MRI/pacs-bridge
docker-compose down

# Stop FastAPI: Press Ctrl+C in terminal
```

---

## Directory Structure

```
Hitbase-MRI/
├── api/                          # FastAPI backend
│   ├── main.py                   # Main API server
│   ├── dicom_converter.py        # NIfTI → DICOM conversion
│   ├── orthanc_client.py         # Orthanc interface
│   ├── requirements.txt          # Python dependencies
│   ├── static/
│   │   └── index.html           # Patient selector UI
│   └── README.md                # API documentation
│
├── pacs-bridge/                  # PACS infrastructure
│   ├── docker-compose.yml        # Orthanc + OHIF containers
│   ├── orthanc.json             # Orthanc configuration
│   ├── ohif-config.js           # OHIF configuration
│   └── orthanc-db/              # DICOM storage (auto-created)
│
├── dicom_cache/                  # Cached DICOM conversions
│   └── BraTS-GLI-XXXXX-XXX/     # Per-patient DICOM files
│
├── data/                         # Source NIfTI data
│   ├── training_data1_v2/
│   ├── training_data_additional/
│   └── validation_data/
│
├── setup_api.bat                 # Setup script
├── start_viewer.bat              # Start all services
└── stop_viewer.bat               # Stop all services
```

---

## Caching System

### How It Works

1. **First Request**: Converts NIfTI → DICOM (~30-60 seconds)
2. **Saved To**: `dicom_cache/{patient_id}/`
3. **Subsequent Requests**: Uses cached DICOM (instant)

### Cache Location

```
Hitbase-MRI/dicom_cache/BraTS-GLI-00005-100/
├── series_1_t1n_slice_0000.dcm
├── series_1_t1n_slice_0001.dcm
├── ...
├── series_2_t1c_slice_0000.dcm
├── ...
├── series_3_t2w_slice_0000.dcm
├── ...
├── series_4_t2f_slice_0000.dcm
├── ...
└── segmentation.dcm
```

### Clear Cache

**Via API:**
```bash
curl -X DELETE http://localhost:8000/api/cache/BraTS-GLI-00005-100
```

**Manually:**
```bash
rm -rf Hitbase-MRI/dicom_cache/BraTS-GLI-00005-100
```

**Clear All:**
```bash
rm -rf Hitbase-MRI/dicom_cache/*
```

---

## Troubleshooting

### Docker Not Running

**Error**: `Cannot connect to Docker daemon`

**Fix**:
1. Open Docker Desktop
2. Wait for it to fully start (green icon)
3. Retry

### Orthanc Connection Failed

**Error**: `Warning: Cannot connect to Orthanc`

**Fix**:
```bash
# Check if Orthanc is running
docker ps

# Should see: orthanc-local

# If not, restart:
cd pacs-bridge
docker-compose restart orthanc
```

### OHIF Not Loading Study

**Check 1**: Verify study in Orthanc
- Go to http://localhost:8042/app/explorer.html
- Should see patient/study listed

**Check 2**: Check browser console (F12)
- Look for CORS errors
- Look for 404 errors on DICOMweb endpoints

**Fix**: Restart OHIF
```bash
cd pacs-bridge
docker-compose restart ohif
```

### Segmentation Not Showing

**Possible causes:**
1. Segmentation file doesn't exist for patient
2. All labels are 0 (empty segmentation)
3. OHIF segmentation panel not opened

**Check**:
```bash
# Verify segmentation exists
ls Hitbase-MRI/data/training_data1_v2/BraTS-GLI-00005-100/*-seg.nii.gz
```

### Conversion Takes Too Long

**First conversion**: Expected 30-60 seconds
- Converting 4 modalities + segmentation
- Creating ~150-200 DICOM files
- Uploading to Orthanc

**Cached conversion**: Should be <1 second

**If always slow**: Check if cache directory exists
```bash
ls Hitbase-MRI/dicom_cache/
```

### Patient Not Found

**Error**: `Patient BraTS-GLI-XXXXX-XXX not found`

**Fix**:
1. Check patient ID spelling
2. Verify patient exists in data directories:
   ```bash
   ls Hitbase-MRI/data/training_data1_v2/ | grep BraTS-GLI-00005-100
   ```
3. Ensure directory structure:
   ```
   BraTS-GLI-00005-100/
   ├── BraTS-GLI-00005-100-t1n.nii.gz
   ├── BraTS-GLI-00005-100-t1c.nii.gz
   ├── BraTS-GLI-00005-100-t2w.nii.gz
   ├── BraTS-GLI-00005-100-t2f.nii.gz
   └── BraTS-GLI-00005-100-seg.nii.gz
   ```

---

## Performance Tips

### Speed Up First Conversion

**Batch pre-convert** common patients:
```python
# In Python console
from api.dicom_converter import convert_patient_to_dicom

patient_ids = ["BraTS-GLI-00005-100", "BraTS-GLI-00006-100", ...]

for pid in patient_ids:
    convert_patient_to_dicom(
        patient_id=pid,
        data_dirs=["data/training_data1_v2"],
        output_cache_dir="dicom_cache"
    )
```

### Reduce Memory Usage

If conversion fails with memory errors:
1. Close other applications
2. Process one patient at a time
3. Clear cache after viewing

---

## Advanced Usage

### API Testing

**Get all patients:**
```bash
curl http://localhost:8000/api/patients
```

**Convert specific patient:**
```bash
curl -X POST http://localhost:8000/api/request-study \
  -H "Content-Type: application/json" \
  -d '{"patient_id": "BraTS-GLI-00005-100"}'
```

**Check cache:**
```bash
curl http://localhost:8000/api/cache/status
```

### Direct OHIF Access

Open study directly in OHIF (if Study UID known):
```
http://localhost:3010/viewer?StudyInstanceUIDs=1.2.826.0.1.3680043.8.498.abc123...
```

### Orthanc CLI

Upload DICOM manually:
```bash
# Using Orthanc's upload endpoint
curl -X POST http://localhost:8042/instances \
  -H "Content-Type: application/dicom" \
  --data-binary @path/to/file.dcm
```

---

## Next Steps

Once the viewer is working:

1. **Add Inference Integration**
   - Run model on-demand for new patients
   - See `api/README.md` for implementation plan

2. **Per-Region Metrics**
   - Add Dice, HD95 for ET, WT, TC, RC
   - Display in UI

3. **Batch Processing**
   - Pre-convert entire dataset
   - Speed up access

4. **Cloud Deployment**
   - Deploy to GCP
   - See `DEPLOYMENT.md`

---

## Support

**Issues?** Check the troubleshooting section above.

**API Docs**: http://localhost:8000/docs

**Logs**:
- Orthanc: `docker logs orthanc-local`
- OHIF: `docker logs ohif-viewer`
- API: Check terminal where `python main.py` is running
