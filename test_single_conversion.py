"""
Test single patient conversion to debug issues
"""
import sys
sys.path.insert(0, 'api')

from api.dicom_converter import convert_patient_to_dicom

# Test configuration
patient_id = "BraTS-GLI-02405-100"
data_dirs = [
    # r"C:\Users\user\OneDrive\Desktop\hitbase\ai-mri\Hitbase-MRI\data\training_data1_v2",
    r"C:\Users\user\OneDrive\Desktop\hitbase\ai-mri\Hitbase-MRI\data\training_data_additional",
    # r"C:\Users\user\OneDrive\Desktop\hitbase\ai-mri\Hitbase-MRI\data\validation_data",
]
output_cache_dir = r"C:\Users\user\OneDrive\Desktop\hitbase\ai-mri\Hitbase-MRI\test_dicom_output"

print("=" * 60)
print(f"Testing conversion for: {patient_id}")
print("=" * 60)

try:
    result = convert_patient_to_dicom(
        patient_id=patient_id,
        data_dirs=data_dirs,
        output_cache_dir=output_cache_dir
    )
    
    print("\n" + "=" * 60)
    print("✓ CONVERSION SUCCESSFUL!")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print(f"Study UID: {result['study_uid']}")
    print(f"Output Dir: {result['dicom_dir']}")
    print(f"Series Count: {result['series_count']}")
    print(f"Has Segmentation: {result['has_segmentation']}")
    print("=" * 60)
    
except Exception as e:
    print("\n" + "=" * 60)
    print("✗ CONVERSION FAILED!")
    print("=" * 60)
    print(f"Error: {e}")
    print("=" * 60)
    
    import traceback
    print("\nFull traceback:")
    traceback.print_exc()

