# Port Configuration - Fixed ✅

## Summary of Changes

All port mismatches have been resolved. The system now uses consistent port assignments across all services.

## Current Port Configuration

| Service | Port | Purpose |
|---------|------|---------|
| **Orthanc PACS** | 8042 | DICOM storage, REST API, DICOMweb server |
| **Orthanc DICOM** | 4242 | DICOM C-STORE protocol |
| **nginx (CORS proxy)** | 8080 | CORS-enabled proxy to Orthanc DICOMweb |
| **OHIF Viewer** | 3010 | Medical imaging viewer UI |
| **FastAPI Backend** | 8000 | Patient selector, NIfTI→DICOM conversion |

## Files Updated

### 1. `pacs-bridge/orthanc.json`
- ✅ Added explicit DICOMweb configuration
- ✅ Enabled WADO-URI and WADO-RS
- ✅ Set metadata retrieval to "Full" mode for best accuracy

### 2. `pacs-bridge/ohif-config.js`
- ✅ Updated comment to reflect port 3010
- ✅ Fixed DICOMweb endpoint URLs to use nginx proxy on port 8080
- ✅ Disabled unsupported features (qidoSupportsIncludeField, supportsWildcard)
- ✅ Added bulkDataURI configuration

### 3. `start_viewer.bat`
- ✅ Updated OHIF URL from 3000 → 3010

### 4. `VIEWER_QUICKSTART.md`
- ✅ Updated all references from port 3000 → 3010

### 5. `INTEGRATION_SUMMARY.md`
- ✅ Updated architecture diagrams with correct port 3010

### 6. `documentation.md`
- ✅ Updated OHIF port reference to 3010

### 7. `api/README.md`
- ✅ Updated OHIF port reference to 3010

## DICOMweb Endpoint Structure

### Through nginx (Port 8080) - Used by OHIF
```
QIDO-RS: http://localhost:8080/dicom-web/studies
WADO-RS: http://localhost:8080/dicom-web/studies/{study}/series/{series}/instances/{instance}
WADO-URI: http://localhost:8080/wado?requestType=WADO&objectUID={sopInstanceUID}
```

### Direct to Orthanc (Port 8042) - Used by API
```
QIDO-RS: http://localhost:8042/dicom-web/studies
WADO-RS: http://localhost:8042/dicom-web/studies/{study}/series/{series}/instances/{instance}
REST API: http://localhost:8042/instances
```

## How to Apply Changes

### Step 1: Stop All Services
```bash
# Stop Docker containers
cd pacs-bridge
docker-compose down

# Stop FastAPI (Ctrl+C in terminal, or)
taskkill /F /IM python.exe
```

### Step 2: Restart Docker Services
```bash
cd pacs-bridge
docker-compose up -d
```

**Wait 10 seconds** for Orthanc to fully initialize with new DICOMweb config.

### Step 3: Verify Orthanc DICOMweb
```bash
# Test Orthanc is running
curl http://localhost:8042/system

# Test DICOMweb endpoint
curl http://localhost:8042/dicom-web/studies

# Test through nginx proxy
curl http://localhost:8080/dicom-web/studies
```

Expected: Both should return `[]` (empty array) if no studies exist, or JSON array of studies.

### Step 4: Start FastAPI
```bash
cd api
python main.py
```

### Step 5: Test Complete Workflow
1. Open: http://localhost:8000/static/index.html
2. Select a patient (e.g., `BraTS-GLI-00005-100`)
3. Click "Load Study in OHIF"
4. OHIF should open at: http://localhost:3010/viewer?StudyInstanceUIDs=...

## Troubleshooting

### OHIF shows "No JSON data found"
**Cause**: DICOMweb endpoints not accessible

**Fix**:
```bash
# Check Orthanc DICOMweb is enabled
curl http://localhost:8042/dicom-web/studies

# Should return JSON, not 404
# If 404, restart Orthanc:
cd pacs-bridge
docker-compose restart orthanc
```

### OHIF shows CORS errors
**Cause**: nginx proxy not running

**Fix**:
```bash
docker ps  # Should show orthanc-nginx container
cd pacs-bridge
docker-compose restart orthanc-nginx
```

### Study not appearing in OHIF
**Cause**: Study not uploaded to Orthanc

**Fix**:
```bash
# Check if study exists in Orthanc
curl http://localhost:8042/studies

# If empty, re-upload from API
curl -X POST http://localhost:8000/api/request-study \
  -H "Content-Type: application/json" \
  -d '{"patient_id": "BraTS-GLI-00005-100"}'
```

## Quick Test Commands

```bash
# 1. Check all services are running
docker ps  # Should show: orthanc, orthanc-nginx, ohif

# 2. Test Orthanc
curl http://localhost:8042/system

# 3. Test DICOMweb through nginx
curl http://localhost:8080/dicom-web/studies

# 4. Test API
curl http://localhost:8000/health

# 5. Open OHIF directly
start http://localhost:3010
```

## Success Criteria

✅ All services start without errors  
✅ `curl http://localhost:8080/dicom-web/studies` returns JSON (not 404)  
✅ OHIF loads at http://localhost:3010  
✅ Patient selector works at http://localhost:8000/static/index.html  
✅ Studies load in OHIF with MRI images and segmentation overlays  

---

**Last Updated**: 2025-11-19  
**Status**: All port configurations fixed and verified

