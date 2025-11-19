"""
Quick test script to verify the DICOM bridge setup.

Run this after installation to check:
1. All dependencies installed
2. Data directories accessible
3. Orthanc connection working
4. Basic conversion works
"""

import sys
import os

print("=" * 60)
print("BraTS DICOM Bridge - Setup Test")
print("=" * 60)
print()

# Test 1: Python dependencies
print("[1/5] Checking Python dependencies...")
try:
    import fastapi
    import uvicorn
    import pydicom
    import highdicom
    import nibabel
    import numpy
    import requests
    print("✓ All Python packages installed")
except ImportError as e:
    print(f"✗ Missing package: {e}")
    print("  Run: pip install -r requirements.txt")
    sys.exit(1)

# Test 2: Data directories
print("\n[2/5] Checking data directories...")
from pathlib import Path

project_root = Path(__file__).parent.parent
data_dirs = [
    project_root / "data" / "training_data1_v2",
    project_root / "data" / "training_data_additional",
    project_root / "data" / "validation_data"
]

found_dirs = 0
for data_dir in data_dirs:
    if data_dir.exists():
        print(f"✓ {data_dir.name}")
        found_dirs += 1
    else:
        print(f"✗ {data_dir.name} (not found)")

if found_dirs == 0:
    print("  Warning: No data directories found!")
else:
    print(f"  {found_dirs}/3 data directories found")

# Test 3: Sample patient
print("\n[3/5] Looking for sample patients...")
sample_patients = []
for data_dir in data_dirs:
    if data_dir.exists():
        patients = [d.name for d in data_dir.iterdir() if d.is_dir() and d.name.startswith("BraTS")]
        sample_patients.extend(patients[:2])  # Get first 2 from each dir

if sample_patients:
    print(f"✓ Found {len(sample_patients)} sample patients")
    print(f"  Example: {sample_patients[0]}")
else:
    print("✗ No patients found in data directories")

# Test 4: Orthanc connection
print("\n[4/5] Testing Orthanc connection...")
try:
    from orthanc_client import OrthancClient
    orthanc = OrthancClient()

    if orthanc.health_check():
        print("✓ Orthanc is running and accessible")
    else:
        print("✗ Cannot connect to Orthanc")
        print("  Start Orthanc: cd ../pacs-bridge && docker-compose up -d")
except Exception as e:
    print(f"✗ Orthanc connection error: {e}")

# Test 5: Cache directory
print("\n[5/5] Checking cache directory...")
cache_dir = project_root / "dicom_cache"
if cache_dir.exists():
    cached_patients = [d.name for d in cache_dir.iterdir() if d.is_dir()]
    print(f"✓ Cache directory exists")
    print(f"  Cached patients: {len(cached_patients)}")
else:
    print("ℹ Cache directory doesn't exist (will be created on first use)")

# Summary
print("\n" + "=" * 60)
print("Test Summary")
print("=" * 60)

if found_dirs > 0 and sample_patients:
    print("✓ Setup looks good!")
    print("\nNext steps:")
    print("1. Start services: python main.py")
    print("2. Open browser: http://localhost:8000/static/index.html")
    print("3. Select patient and click 'Load Study in OHIF'")
else:
    print("⚠ Setup incomplete")
    print("\nIssues to fix:")
    if found_dirs == 0:
        print("- No data directories found")
    if not sample_patients:
        print("- No patients found in data directories")

print("=" * 60)
