# Import Error Fix Guide

## Problem Diagnosis

### Error Message
```
ImportError: cannot import name 'EarlyStopping' from 'logging_utils' (/workspace/code/logging_utils.py)
```

### Root Cause
**The container is running OLD code files that don't have the `EarlyStopping` class.**

Your local files are up-to-date (EarlyStopping exists), but the container at `/workspace/code/logging_utils.py` has an outdated version.

---

## Verification

### Local Files (✓ CORRECT)
```python
# Tested locally - works perfectly
>>> from logging_utils import EarlyStopping
SUCCESS: EarlyStopping import works

# All exports from logging_utils.py:
- EarlyStopping  ← THIS EXISTS LOCALLY
- format_time
- get_lr
- load_checkpoint
- save_checkpoint
- save_metrics_to_json
```

### Container Files (✗ OUTDATED)
The container's `/workspace/code/logging_utils.py` is missing the `EarlyStopping` class that was added recently.

---

## Solution: Sync Files to Container

You need to copy the updated files from your local machine to the container. Here are your options:

### Option 1: Re-upload All Code Files (RECOMMENDED)

If you're using RunPod/Lambda Labs/similar:

1. **Stop the current training** (if running)

2. **Upload the entire `code/` directory** to the container:
   ```bash
   # From your local machine
   cd c:\Users\user\OneDrive\Desktop\hitbase\ai-mri\Hitbase-MRI

   # If using rsync (Linux/Mac):
   rsync -av code/ user@container:/workspace/code/

   # If using scp:
   scp code/*.py user@container:/workspace/code/

   # If using RunPod/Lambda Labs web interface:
   # - Use the file upload feature to upload the entire code/ folder
   ```

3. **Verify the upload**:
   ```bash
   # SSH into container
   cd /workspace/code
   python -c "from logging_utils import EarlyStopping; print('SUCCESS')"
   ```

4. **Restart training**:
   ```bash
   ./run.sh my_experiment
   ```

---

### Option 2: Mount Local Directory (For Development)

If your container supports volume mounting:

```bash
# When starting the container:
docker run -v c:\Users\user\OneDrive\Desktop\hitbase\ai-mri\Hitbase-MRI\code:/workspace/code ...
```

Or for RunPod, use their "Network Volume" feature.

**Benefit**: Local edits automatically reflect in container.

---

### Option 3: Manual File Copy (Quick Fix)

If you only want to update specific files:

```bash
# SSH into your container
cd /workspace/code

# Backup old file
cp logging_utils.py logging_utils.py.old

# Download new version (if you have access to GitHub/cloud storage)
# OR paste the content manually
nano logging_utils.py
# (paste the updated content)
```

---

## Files That Need to Be Synced

Based on recent changes, these files MUST be updated in the container:

### Critical Files (Must Update)
1. **logging_utils.py** - Contains new `EarlyStopping` class
2. **training.py** - Updated to use `EarlyStopping` and new checkpointing
3. **train.py** - Updated with CUDA optimizations and early stopping integration
4. **inference.py** - Updated `sw_batch_size` from 1 to 2
5. **data_handling.py** - Updated with pin_memory fixes

### Supporting Files (Should Update)
6. **models.py** - (No recent changes, but sync for consistency)
7. **losses.py** - (No recent changes, but sync for consistency)
8. **metrics.py** - (No recent changes, but sync for consistency)

### Shell Scripts
9. **run.sh** - Updated with `ulimit` fix

---

## Verification Checklist

After syncing files, verify everything is working:

### 1. Check Import Success
```bash
cd /workspace/code
python -c "from logging_utils import EarlyStopping; print('OK')"
python -c "from training import create_trainer; print('OK')"
python -c "from train import main; print('OK')"
```

Expected output:
```
OK
OK
OK
```

### 2. Check File Timestamps
```bash
ls -lh /workspace/code/*.py
```

All `.py` files should have recent timestamps (today's date).

### 3. Test Training Start
```bash
cd /workspace/code
python train.py --profile h100 --epochs 1
```

Should see:
```
✓ CUDA optimizations enabled: TF32 + cuDNN benchmark
Hardware supports BF16. Using BF16 for mixed precision.
✓ Early stopping enabled:
  Patience: 25 epochs
  ...
```

---

## Common Sync Issues

### Issue 1: Permission Denied
```bash
# Solution: Use sudo or check file ownership
sudo chown -R $(whoami):$(whoami) /workspace/code
```

### Issue 2: Files Not Updating
```bash
# Solution: Clear Python cache
cd /workspace/code
rm -rf __pycache__/
rm -f *.pyc
```

### Issue 3: Old Imports Still Failing
```bash
# Solution: Restart Python kernel / Restart container
# In Jupyter: Kernel → Restart
# In terminal: exit and reconnect
# In RunPod: Stop and start the pod
```

---

## Prevention: Keep Files in Sync

To avoid this issue in the future:

### Method 1: Use Git
```bash
# Initialize repo (locally)
cd c:\Users\user\OneDrive\Desktop\hitbase\ai-mri\Hitbase-MRI
git init
git add code/
git commit -m "Updated training scripts"
git push origin main

# Pull in container
cd /workspace
git clone <your-repo-url>
# Or: git pull
```

### Method 2: Use rsync Automation
```bash
# Create sync script (sync_to_container.sh)
#!/bin/bash
rsync -av --progress code/ user@container:/workspace/code/
```

### Method 3: Use IDE Remote Development
- VS Code Remote-SSH
- PyCharm Professional Remote Interpreter
- JetBrains Gateway

These automatically sync files on save.

---

## Quick Fix Script

Save this as `sync_code.sh` locally:

```bash
#!/bin/bash
# Sync local code to container

CONTAINER_USER="your_user"
CONTAINER_HOST="your_container_ip"
CONTAINER_PATH="/workspace/code"

echo "Syncing code files to container..."

# Critical Python files
scp code/logging_utils.py ${CONTAINER_USER}@${CONTAINER_HOST}:${CONTAINER_PATH}/
scp code/training.py ${CONTAINER_USER}@${CONTAINER_HOST}:${CONTAINER_PATH}/
scp code/train.py ${CONTAINER_USER}@${CONTAINER_HOST}:${CONTAINER_PATH}/
scp code/inference.py ${CONTAINER_USER}@${CONTAINER_HOST}:${CONTAINER_PATH}/
scp code/data_handling.py ${CONTAINER_USER}@${CONTAINER_HOST}:${CONTAINER_PATH}/

# Shell scripts
scp code/run.sh ${CONTAINER_USER}@${CONTAINER_HOST}:${CONTAINER_PATH}/

echo "Done! Verify with:"
echo "  ssh ${CONTAINER_USER}@${CONTAINER_HOST} 'cd ${CONTAINER_PATH} && python -c \"from logging_utils import EarlyStopping; print(\\\"OK\\\")\"'"
```

Run:
```bash
chmod +x sync_code.sh
./sync_code.sh
```

---

## Summary

**The code is correct** - all imports are valid and modules are coherent.

**The problem** is a file sync issue between your local development machine and the training container.

**The solution** is to upload/sync the updated Python files to the container.

**Recommended**: Set up automated syncing (Git, rsync, or IDE remote features) to prevent this in the future.
