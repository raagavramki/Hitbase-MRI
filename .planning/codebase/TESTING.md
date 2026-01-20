# Testing Patterns

**Analysis Date:** 2026-01-20

## Test Framework

**Runner:**
- No formal test runner detected (no pytest.ini, tox.ini, or unittest configuration)
- Manual test scripts used instead of automated test suites

**Assertion Library:**
- Standard Python `assert` statements
- Example from `test_gcs_integration.py`:
  ```python
  assert hasattr(config, 'use_gcs'), "Missing use_gcs field"
  assert hasattr(config, 'gcs_bucket'), "Missing gcs_bucket field"
  ```

**Run Commands:**
```bash
python test_gcs_integration.py       # Test GCS integration
python test_setup.py                 # Test DICOM bridge setup
python code/metrics.py               # Run metrics module self-test
python code/logging_utils.py         # Run logging utils self-test
```

## Test File Organization

**Location:**
- Co-located at project root (e.g., `test_gcs_integration.py`, `test_single_conversion.py`)
- Co-located with API code (e.g., `api/test_setup.py`)
- No dedicated `tests/` directory

**Naming:**
- Prefix: `test_` (e.g., `test_gcs_integration.py`, `test_setup.py`)
- Descriptive names indicating what's being tested

**Structure:**
```
project_root/
├── test_gcs_integration.py      # GCS integration tests
├── test_single_conversion.py    # DICOM conversion test
├── api/
│   └── test_setup.py            # DICOM bridge setup test
└── code/
    ├── metrics.py               # Has if __name__ == "__main__" self-test
    └── logging_utils.py         # Has if __name__ == "__main__" self-test
```

## Test Structure

**Suite Organization:**
```python
def test_imports():
    """Test that all required modules can be imported"""
    print("\n" + "="*60)
    print("Testing Imports")
    print("="*60)

    try:
        from gcs_handle import GCSDataHandler
        print("✓ gcs_handle imported")
    except ImportError as e:
        print(f"✗ Failed to import gcs_handle: {e}")
        return False

    return True

def main():
    """Run all tests"""
    tests = [
        ("Imports", test_imports),
        ("Environment Detection", test_environment_detection),
        ("GCS Connection", test_gcs_connection),
    ]

    results = []
    for name, test_func in tests:
        try:
            result = test_func()
            results.append((name, result))
        except Exception as e:
            print(f"\n✗ Test failed with exception: {e}")
            results.append((name, False))

    # Summary
    all_passed = all(result for _, result in results)
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
```

**Patterns:**
- Test functions return `bool` (True = pass, False = fail)
- Main runner collects results and prints summary
- Print-based output rather than test framework assertions
- Visual indicators: `✓` for pass, `✗` for fail, `⚠` for warnings

## Mocking

**Framework:**
- No mocking framework detected (no `unittest.mock`, `pytest-mock`, etc.)

**Patterns:**
- Live integration tests rather than mocked tests
- Tests check for actual service availability (e.g., Orthanc, GCS)
- Graceful handling when services unavailable:
  ```python
  if orthanc.health_check():
      print("✓ Orthanc is running and accessible")
  else:
      print("✗ Cannot connect to Orthanc")
      print("  Start Orthanc: cd ../pacs-bridge && docker-compose up -d")
  ```

**What to Mock:**
- Not currently mocked: External services (GCS, Orthanc, Vertex AI)
- Tests provide helpful error messages when services unavailable

**What NOT to Mock:**
- Core logic (data processing, model inference, metrics calculation)

## Fixtures and Factories

**Test Data:**
- Dummy data generated inline:
  ```python
  # From code/metrics.py
  pred = torch.randn(2, 5, 32, 32, 32)  # Batch of 2, 5 classes
  target = torch.randint(0, 5, (2, 1, 32, 32, 32))  # Integer labels

  metrics = metrics_calc(pred, target, compute_hausdorff=False)
  print(f"✓ Computed metrics: {metrics}")
  ```

**Location:**
- No dedicated fixtures directory
- Test data created inline within test functions

## Coverage

**Requirements:**
- No coverage requirements or configuration detected
- No `.coveragerc` or coverage tool integration

**View Coverage:**
- Not applicable (no coverage tooling in place)

## Test Types

**Unit Tests:**
- Module-level self-tests in `if __name__ == "__main__"` blocks
- Test individual components in isolation
- Examples:
  - `code/metrics.py`: Tests `MetricsCalculator` with dummy tensors
  - `code/logging_utils.py`: Tests time formatting and metrics serialization

**Integration Tests:**
- Manual integration test scripts at project root
- Test end-to-end workflows:
  - `test_gcs_integration.py`: Tests GCS client, environment detection, data downloading
  - `test_setup.py`: Tests DICOM bridge setup, Orthanc connection, data directories
- Require actual services to be running (not isolated)

**E2E Tests:**
- Not implemented
- Would require full pipeline: data → model → inference → DICOM → OHIF

## Common Patterns

**Self-Test Pattern:**
Module files include `if __name__ == "__main__"` blocks for quick validation:
```python
# Example usage
if __name__ == "__main__":
    """
    Test the metrics calculator.
    """
    print("Testing metrics calculator...")

    metrics_calc = MetricsCalculator()
    print("✓ Created metrics calculator")

    # Test with dummy data
    pred = torch.randn(2, 5, 32, 32, 32)
    target = torch.randint(0, 5, (2, 1, 32, 32, 32))

    metrics = metrics_calc(pred, target, compute_hausdorff=False)
    print(f"✓ Computed metrics: {metrics}")

    print("\n✓ All metrics tests passed!")
```

**Integration Test Pattern:**
Standalone scripts with multiple test functions and summary reporting:
```python
def test_feature_1():
    """Test specific feature"""
    # Setup
    # Execute
    # Verify
    return True/False

def test_feature_2():
    """Test another feature"""
    return True/False

def main():
    tests = [
        ("Feature 1", test_feature_1),
        ("Feature 2", test_feature_2),
    ]

    results = []
    for name, func in tests:
        try:
            result = func()
            results.append((name, result))
        except Exception as e:
            print(f"✗ {name} failed: {e}")
            results.append((name, False))

    # Print summary
    for name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {name}")

    return 0 if all(r for _, r in results) else 1

if __name__ == "__main__":
    sys.exit(main())
```

**Environment Check Pattern:**
Tests verify environment setup before running:
```python
# Test 1: Dependencies
try:
    import fastapi
    import pydicom
    import nibabel
    print("✓ All Python packages installed")
except ImportError as e:
    print(f"✗ Missing package: {e}")
    print("  Run: pip install -r requirements.txt")
    sys.exit(1)

# Test 2: Data directories
data_dirs = [Path("data/training_data1_v2")]
found_dirs = sum(1 for d in data_dirs if d.exists())
print(f"  {found_dirs}/3 data directories found")

# Test 3: External services
if orthanc.health_check():
    print("✓ Orthanc is running")
else:
    print("✗ Cannot connect to Orthanc")
```

**Graceful Failure Pattern:**
Tests provide actionable error messages:
```python
try:
    gcs_handler = GCSDataHandler(bucket_name="brats-data")
    print("✓ GCS client initialized")
except Exception as e:
    print(f"⚠ GCS connection failed: {e}")
    print("\nTo fix authentication:")
    print("  gcloud auth application-default login")
    return True  # Don't fail test, just warn
```

## Test Workflow

**Current Workflow:**
1. Developer runs manual test scripts before deployment
2. Tests print visual status indicators (✓/✗/⚠)
3. Tests return exit codes for CI/CD integration potential
4. No automated test running on commit/push

**Recommended Usage:**
```bash
# Before deploying to GCP
python test_gcs_integration.py

# Before starting DICOM bridge
cd api && python test_setup.py

# Quick module validation
python code/metrics.py
python code/logging_utils.py
```

## Testing Philosophy

**Current Approach:**
- Manual integration testing over unit testing
- Visual, human-readable test output
- Tests double as documentation (show how to use features)
- Graceful degradation when optional services unavailable
- Helpful error messages guide setup

**Missing (Opportunities for Improvement):**
- Automated test running (pytest integration)
- Test coverage measurement
- Mocked unit tests for core logic
- Continuous integration test automation
- Regression test suite for model outputs

---

*Testing analysis: 2026-01-20*
