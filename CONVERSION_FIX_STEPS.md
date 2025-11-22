# DICOM Conversion Fix - Step by Step

## Current Status

**Problem**: Conversion is failing with 500 Internal Server Error after fixing UID generation.

**Symptoms**:
- Warnings about field length (StudyID, SeriesDescription > 16 chars)
- Warnings about PatientName format
- 500 error during segmentation conversion

## Fixes Applied

### 1. ✅ Fixed UID Generation
- Changed from hexadecimal to numeric-only UIDs
- UIDs now use `int.from_bytes()` to ensure digits only

### 2. ✅ Fixed DICOM Field Lengths
- `StudyID`: Truncated to 16 characters (VR: SH max length)
- `SeriesDescription`: Truncated to 64 characters (VR: LO max length)

### 3. ✅ Added Error Handling
- Segmentation conversion now wrapped in try/catch
- Continues without segmentation if it fails
- Better error logging in API

### 4. ✅ Improved Upload Logging
- Shows progress every 100 files
- Limits error spam to first 3 errors
- Returns error details in response

## How to Test

### Option 1: Test Conversion Directly (Recommended)
```bash
cd C:\Users\user\OneDrive\Desktop\hitbase\ai-mri\Hitbase-MRI
python test_single_conversion.py
```

This will:
- Convert one patient directly
- Show full error traceback if it fails
- Save output to `test_dicom_output/` directory

### Option 2: Test Through API
```bash
# 1. Restart API
cd api
python main.py

# 2. In browser, open:
http://localhost:8000/static/index.html

# 3. Select patient and click "Load Study in OHIF"
```

## Expected Behavior

### Success Case:
```
Converting patient BraTS-GLI-00005-100...
  Converting t1n...
  Converting t1c...
  Converting t2w...
  Converting t2f...
  Converting segmentation...
✓ Conversion complete for BraTS-GLI-00005-100

Uploading 728 DICOM files to Orthanc...
  Progress: 100/728 uploaded...
  Progress: 200/728 uploaded...
  ...
✓ Upload complete: 728 successful, 0 errors
```

### Partial Success (MRI only, no segmentation):
```
Converting patient BraTS-GLI-00005-100...
  Converting t1n...
  Converting t1c...
  Converting t2w...
  Converting t2f...
  Converting segmentation...
  WARNING: Segmentation conversion failed: [error message]
  Continuing without segmentation...
✓ Conversion complete for BraTS-GLI-00005-100

Uploading 724 DICOM files to Orthanc...
  Progress: 100/724 uploaded...
  ...
✓ Upload complete: 724 successful, 0 errors
```

## If Still Failing

### Check the Error Message
Run `test_single_conversion.py` and look at the full traceback.

### Common Issues:

#### 1. Missing NIfTI Files
```
Error: Missing t1n for patient BraTS-GLI-00005-100
```
**Fix**: Check patient directory has all 4 modalities + segmentation

#### 2. Segmentation Conversion Error
```
WARNING: Segmentation conversion failed: ...
```
**Fix**: This is OK - MRI images will still work, just no overlay

#### 3. highdicom Error
```
Error in create_dicom_seg: ...
```
**Fix**: Check if highdicom is installed:
```bash
pip install highdicom
```

## Alternative: Use nii2dcm Library

If conversion continues to fail, we can switch to using the `nii2dcm` library:

```bash
cd C:\Users\user\OneDrive\Desktop\hitbase\ai-mri\nii2dcm
pip install .
```

Then modify `api/dicom_converter.py` to use nii2dcm instead of our custom code.

## Next Steps

1. **Run test**: `python test_single_conversion.py`
2. **Check output**: Look for errors in console
3. **If successful**: Clear cache and restart API
4. **If failed**: Share the full error traceback

## Files Modified

1. ✅ `api/dicom_converter.py` - Fixed UIDs, field lengths, error handling
2. ✅ `api/orthanc_client.py` - Better upload logging
3. ✅ `api/main.py` - Better error logging
4. ✅ `test_single_conversion.py` - New test script

---

**Status**: Ready to test  
**Action**: Run `python test_single_conversion.py`

