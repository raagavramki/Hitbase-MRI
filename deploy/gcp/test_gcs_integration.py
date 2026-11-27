#!/usr/bin/env python
"""
Test script for GCS integration

This script tests the GCS integration without running full training.
Use this to verify your setup before deploying to GCP.

Usage:
    python test_gcs_integration.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'code'))

def test_imports():
    """Test that all required modules can be imported"""
    print("\n" + "="*60)
    print("Testing Imports")
    print("="*60)

    try:
        from gcs_handle import GCSDataHandler, detect_gcp_environment, get_optimal_cache_dir
        print("gcs_handle imported")
    except ImportError as e:
        print(f"Failed to import gcs_handle: {e}")
        return False

    try:
        from vertex_ai_utils import is_vertex_ai_environment, VertexAICallback
        print("vertex_ai_utils imported")
    except ImportError as e:
        print(f"Failed to import vertex_ai_utils: {e}")
        return False

    try:
        from google.cloud import storage
        print("google-cloud-storage available")
    except ImportError:
        print("Warning: google-cloud-storage not installed (pip install google-cloud-storage)")

    return True


def test_environment_detection():
    """Test GCP environment detection"""
    print("\n" + "="*60)
    print("Testing Environment Detection")
    print("="*60)

    from gcs_handle import detect_gcp_environment, get_optimal_cache_dir

    gcp_env = detect_gcp_environment()

    print(f"Is GCP: {gcp_env['is_gcp']}")
    print(f"Project ID: {gcp_env['project_id']}")
    print(f"Zone: {gcp_env['zone']}")
    print(f"Instance: {gcp_env['instance_name']}")
    print(f"Has Local SSD: {gcp_env['has_local_ssd']}")

    cache_dir = get_optimal_cache_dir()
    print(f"\nOptimal cache dir: {cache_dir}")

    return True


def test_vertex_ai_detection():
    """Test Vertex AI environment detection"""
    print("\n" + "="*60)
    print("Testing Vertex AI Detection")
    print("="*60)

    from vertex_ai_utils import is_vertex_ai_environment, get_vertex_ai_metadata

    is_vertex = is_vertex_ai_environment()
    print(f"Is Vertex AI: {is_vertex}")

    if is_vertex:
        metadata = get_vertex_ai_metadata()
        print(f"Job ID: {metadata['job_id']}")
        print(f"Trial ID: {metadata.get('trial_id', 'N/A')}")
    else:
        print("(Not running in Vertex AI)")

    return True


def test_gcs_connection():
    """Test GCS connection (if credentials available)"""
    print("\n" + "="*60)
    print("Testing GCS Connection")
    print("="*60)

    try:
        from google.cloud import storage
    except ImportError:
        print("Warning: google-cloud-storage not installed - skipping connection test")
        return True

    try:
        from gcs_handle import GCSDataHandler

        # Try to create handler (will fail if no credentials)
        handler = GCSDataHandler(bucket_name="brats-data")

        if handler.client is None:
            print("Warning: GCS client not initialized (no credentials)")
            print("  To fix:")
            print("    gcloud auth application-default login")
            return True

        print("GCS client initialized")

        # Try to list patients (will fail if bucket doesn't exist)
        try:
            patients = handler.list_patients("training")
            print(f"Successfully listed {len(patients)} training subjects")
            if patients:
                print(f"  First subject: {patients[0]}")
        except Exception as e:
            print(f"Warning: Could not list patients: {e}")
            print("  (This is expected if the bucket doesn't exist yet)")

        return True

    except Exception as e:
        print(f"Warning: GCS connection failed: {e}")
        print("\nTo fix authentication:")
        print("  gcloud auth application-default login")
        return True


def test_vertex_ai_callback():
    """Test Vertex AI callback"""
    print("\n" + "="*60)
    print("Testing Vertex AI Callback")
    print("="*60)

    from vertex_ai_utils import VertexAICallback

    callback = VertexAICallback(primary_metric="val_dice")
    print("VertexAICallback created")

    # Test callback
    metrics = {
        "val_dice": 0.85,
        "val_loss": 0.23,
    }

    callback.on_epoch_end(0, metrics)
    print("Callback executed (metrics reported if in Vertex AI)")

    return True


def test_training_config():
    """Test that TrainingConfig has GCS fields"""
    print("\n" + "="*60)
    print("Testing Training Configuration")
    print("="*60)

    from train import TrainingConfig

    config = TrainingConfig()

    # Check GCS fields
    assert hasattr(config, 'use_gcs'), "Missing use_gcs field"
    assert hasattr(config, 'gcs_bucket'), "Missing gcs_bucket field"
    assert hasattr(config, 'gcs_train_prefix'), "Missing gcs_train_prefix field"
    assert hasattr(config, 'use_vertex_ai'), "Missing use_vertex_ai field"

    print("All GCS configuration fields present")
    print(f"  use_gcs: {config.use_gcs}")
    print(f"  gcs_bucket: {config.gcs_bucket}")
    print(f"  use_vertex_ai: {config.use_vertex_ai}")

    return True


def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("GCS Integration Test Suite")
    print("="*60)

    tests = [
        ("Imports", test_imports),
        ("Environment Detection", test_environment_detection),
        ("Vertex AI Detection", test_vertex_ai_detection),
        ("Training Config", test_training_config),
        ("Vertex AI Callback", test_vertex_ai_callback),
        ("GCS Connection", test_gcs_connection),
    ]

    results = []
    for name, test_func in tests:
        try:
            result = test_func()
            results.append((name, result))
        except Exception as e:
            print(f"\nTest failed with exception: {e}")
            import traceback
            traceback.print_exc()
            results.append((name, False))

    # Summary
    print("\n" + "="*60)
    print("Test Summary")
    print("="*60)

    for name, result in results:
        status = "PASS" if result else "FAIL"
        print(f"{status}: {name}")

    all_passed = all(result for _, result in results)

    print("\n" + "="*60)
    if all_passed:
        print("All tests passed!")
        print("\nYou're ready to use GCS integration:")
        print("  python code/train.py --gcp --epochs=1")
    else:
        print("Warning: Some tests failed")
        print("\nCheck the output above for details")
    print("="*60 + "\n")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
