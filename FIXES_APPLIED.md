# Fixes Applied

## Issue 1: FileDataset Error ✅ FIXED

**Error Message:**
```
Error: Conversion failed: FileDataset.__init__() got an unexpected keyword argument 'filename'
```

**Root Cause:**
The `FileDataset` constructor in pydicom doesn't accept `filename` as a keyword argument. It expects positional arguments.

**Fix Applied:**
Changed in `api/dicom_converter.py` line 158:

**Before:**
```python
ds = FileDataset(
    filename="",
    dataset={},
    file_meta=file_meta,
    preamble=b"\0" * 128
)
```

**After:**
```python
ds = FileDataset(
    "",  # filename (positional argument)
    {},  # dataset (positional argument)
    file_meta=file_meta,
    preamble=b"\0" * 128
)
```

**Status:** ✅ Fixed - Restart the API server to apply changes

---

## Issue 2: Docker Desktop Not Running ⚠️ USER ACTION REQUIRED

**Error Message:**
```
unable to get image 'ohif/app:latest': error during connect:
open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.
```

**Root Cause:**
Docker Desktop is not running on your system.

**Fix Steps:**

### Step 1: Check Docker Status
Run the helper script:
```bash
check_docker.bat
```

### Step 2: Start Docker Desktop

**Option A: If Docker Desktop is installed but not running**
1. Open Docker Desktop application (search in Start menu)
2. Wait for it to fully start (you'll see a green icon in system tray)
3. Verify it's running: `docker ps` should work without errors

**Option B: If Docker Desktop is not installed**
1. Download Docker Desktop for Windows:
   https://www.docker.com/products/docker-desktop
2. Install it (requires Windows 10/11 with WSL2 or Hyper-V)
3. Start Docker Desktop
4. Wait for initialization (first start can take 2-3 minutes)

### Step 3: Verify Docker is Working
```bash
docker --version
docker ps
```

Both commands should work without errors.

### Step 4: Pull Images and Start Services
```bash
cd Hitbase-MRI/pacs-bridge
docker-compose pull
docker-compose up -d
```

---

## Summary

| Issue | Status | Action Required |
|-------|--------|-----------------|
| FileDataset parameter | ✅ Fixed | Restart API server |
| Docker Desktop | ⚠️ Manual fix | Start Docker Desktop |

---

## How to Proceed

### If Docker Desktop is now running:

**Terminal 1: Start Docker services**
```bash
cd Hitbase-MRI/pacs-bridge
docker-compose up -d
```

Wait for services to start (~30 seconds), then verify:
```bash
docker ps
```

You should see:
- `orthanc-local` (running)
- `ohif-viewer` (running)

**Terminal 2: Start API (with fix applied)**
```bash
cd Hitbase-MRI/api
python main.py
```

**Browser:**
```
http://localhost:8000/static/index.html
```

---

## Troubleshooting

### Docker Desktop won't start
- **Check system requirements**: Windows 10/11 64-bit with WSL2 or Hyper-V
- **Enable virtualization**: Check BIOS settings (VT-x/AMD-V)
- **Check WSL2**: Run `wsl --list --verbose` in PowerShell
- **Restart computer**: Sometimes required after Docker installation

### API still shows error after restart
```bash
# Kill existing API process
taskkill /F /IM python.exe

# Restart API
cd Hitbase-MRI/api
python main.py
```

### Docker containers won't start
```bash
# Check logs
docker logs orthanc-local
docker logs ohif-viewer

# Restart containers
docker-compose restart
```

---

## Quick Test

Once both fixes are applied and Docker is running:

1. Open: http://localhost:8000/static/index.html
2. Select: `BraTS-GLI-00005-100` (or any patient)
3. Click: "Load Study in OHIF"
4. Expected: Conversion succeeds, OHIF opens with MRI + segmentation

If you see the study in OHIF with colored segmentation overlay, **everything is working!** ✅
