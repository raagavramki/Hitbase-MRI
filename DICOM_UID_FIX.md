# DICOM UID Fix - Upload Errors Resolved ✅

## Problem Identified

**Error**: 728 DICOM files failed to upload to Orthanc with error:
```
Invalid value for VR UI: '1.2.826.0.1.3680043.8.498.6ea1e7f730b8b15d'
```

**Root Cause**: DICOM UIDs were being generated with **hexadecimal characters** (a-f), which are **invalid** in DICOM UIDs.

### DICOM UID Rules
- ✅ **Allowed**: Digits (0-9) and dots (.)
- ❌ **Not Allowed**: Letters (a-f), special characters

### What Was Wrong
```python
# OLD CODE (BROKEN)
hash_obj = hashlib.sha256(f"study_{patient_id}".encode())
suffix = hash_obj.hexdigest()[:16]  # Returns hex like "6ea1e7f730b8b15d"
return f"1.2.826.0.1.3680043.8.498.{suffix}"  # INVALID!
```

This generated UIDs like: `1.2.826.0.1.3680043.8.498.6ea1e7f730b8b15d` ❌

## Solution Applied

### Fixed UID Generation (`api/dicom_converter.py`)

```python
# NEW CODE (FIXED)
hash_obj = hashlib.sha256(f"study_{patient_id}".encode())
hash_int = int.from_bytes(hash_obj.digest()[:8], byteorder='big')
suffix = str(hash_int)[:16]  # Returns digits only like "7234567890123456"
return f"1.2.826.0.1.3680043.8.498.{suffix}"  # VALID!
```

This generates UIDs like: `1.2.826.0.1.3680043.8.498.7234567890123456` ✅

### Functions Fixed
1. ✅ `generate_study_uid()` - Study Instance UID
2. ✅ `generate_series_uid()` - Series Instance UID  
3. ✅ `generate_frame_of_reference_uid()` - Frame of Reference UID

### Improved Error Logging (`api/orthanc_client.py`)
- Shows progress every 100 files
- Prints first 3 errors in detail
- Returns error details in response
- Prevents console spam with 728 error messages

## How to Apply the Fix

### Step 1: Clear Bad Cache
The old DICOM files have invalid UIDs and must be deleted:

```bash
clear_cache_and_restart.bat
```

This will:
1. Stop all services
2. Delete `dicom_cache/` directory (old invalid DICOM files)
3. Delete `pacs-bridge/orthanc-db/` (Orthanc database)
4. Restart everything with clean slate

### Step 2: Regenerate DICOM Files
1. Open: http://localhost:8000/static/index.html
2. Select a patient (e.g., `BraTS-GLI-00005-100`)
3. Click "Load Study in OHIF"
4. **New DICOM files will be generated with VALID UIDs**

### Step 3: Verify Upload Success
Watch the API console output:
```
Uploading 728 DICOM files to Orthanc...
  Progress: 100/728 uploaded...
  Progress: 200/728 uploaded...
  ...
✓ Upload complete: 728 successful, 0 errors
```

Expected: **0 errors** ✅

## Testing

### Test Single Patient
```bash
# 1. Clear cache and restart
clear_cache_and_restart.bat

# 2. Load one patient through UI
# Open: http://localhost:8000/static/index.html
# Select: BraTS-GLI-00005-100
# Click: Load Study in OHIF

# 3. Verify in Orthanc
curl http://localhost:8042/studies
# Should return JSON array with 1 study

# 4. Verify in OHIF
# Should open at: http://localhost:3010/viewer?StudyInstanceUIDs=...
# Should show: 4 MRI series + segmentation overlay
```

### Verify UID Format
Check a generated DICOM file:
```python
import pydicom
ds = pydicom.dcmread('dicom_cache/BraTS-GLI-00005-100/series_1_T1_slice_0000.dcm')
print(ds.StudyInstanceUID)
# Should be: 1.2.826.0.1.3680043.8.498.1234567890123456 (digits only)
```

## Expected Results

### Before Fix
```
Uploading 728 DICOM files to Orthanc...
  Error uploading series_1_T1_slice_0000.dcm: Invalid value for VR UI
  Error uploading series_1_T1_slice_0001.dcm: Invalid value for VR UI
  ...
✓ Upload complete: 0 successful, 728 errors
```

### After Fix
```
Uploading 728 DICOM files to Orthanc...
  Progress: 100/728 uploaded...
  Progress: 200/728 uploaded...
  Progress: 300/728 uploaded...
  Progress: 400/728 uploaded...
  Progress: 500/728 uploaded...
  Progress: 600/728 uploaded...
  Progress: 700/728 uploaded...
✓ Upload complete: 728 successful, 0 errors
```

## Why This Happened

The original code used `hexdigest()` which returns hexadecimal string (0-9, a-f).
DICOM UIDs are strictly numeric, so any UID containing letters is rejected by Orthanc.

The fix converts the hash to an integer first, then to a string, ensuring only digits.

## Files Modified

1. ✅ `api/dicom_converter.py` - Fixed UID generation (3 functions)
2. ✅ `api/orthanc_client.py` - Improved error logging
3. ✅ `clear_cache_and_restart.bat` - New script to clear bad cache

## Next Steps

1. **Run**: `clear_cache_and_restart.bat`
2. **Test**: Load one patient through UI
3. **Verify**: 0 upload errors in console
4. **Confirm**: Study appears in OHIF with images

---

**Status**: Fixed and ready to test ✅  
**Impact**: All future DICOM conversions will use valid UIDs  
**Action Required**: Clear cache and regenerate DICOM files

