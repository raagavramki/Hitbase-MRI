"""
DICOM Converter - NIfTI to DICOM conversion for BraTS MRI data

This module converts BraTS NIfTI files (4 MR modalities + segmentation) to DICOM format
for visualization in OHIF viewer via Orthanc PACS.

Key functions:
- nifti_to_dicom_series: Convert single NIfTI modality to DICOM series
- create_dicom_seg: Convert segmentation NIfTI to DICOM SEG with color-coded segments
- convert_patient_to_dicom: Main orchestrator for full patient conversion
"""

import os
import hashlib
from pathlib import Path
from typing import Optional
from datetime import datetime

import numpy as np
import nibabel as nib
import pydicom
from pydicom.dataset import Dataset, FileDataset
from pydicom.uid import generate_uid, ImplicitVRLittleEndian
import highdicom as hd
from highdicom.seg import Segmentation, SegmentDescription
from highdicom.sr import CodedConcept


# ==================== UID Generation ====================

def generate_study_uid(patient_id: str) -> str:
    """
    Generate deterministic Study UID from patient ID.
    Same patient always gets same Study UID.

    DICOM UIDs can only contain digits (0-9) and dots (.).
    We use pydicom's prefix and add a deterministic numeric suffix.
    """
    hash_obj = hashlib.sha256(f"study_{patient_id}".encode())
    # Convert hash to integer (digits only)
    hash_int = int.from_bytes(hash_obj.digest()[:8], byteorder='big')
    # Use pydicom's UID prefix and add our deterministic suffix
    return f"1.2.826.0.1.3680043.8.498.{hash_int}"


def generate_series_uid(patient_id: str, series_number: int) -> str:
    """
    Generate deterministic Series UID.
    DICOM UIDs can only contain digits (0-9) and dots (.).
    """
    hash_obj = hashlib.sha256(f"series_{patient_id}_{series_number}".encode())
    hash_int = int.from_bytes(hash_obj.digest()[:8], byteorder='big')
    return f"1.2.826.0.1.3680043.8.498.{hash_int}"


def generate_frame_of_reference_uid(patient_id: str) -> str:
    """
    Generate FrameOfReference UID - MUST be same for all series of one patient.
    DICOM UIDs can only contain digits (0-9) and dots (.).
    """
    hash_obj = hashlib.sha256(f"frame_{patient_id}".encode())
    hash_int = int.from_bytes(hash_obj.digest()[:8], byteorder='big')
    return f"1.2.826.0.1.3680043.8.498.{hash_int}"


# ==================== Geometry Extraction ====================

def extract_dicom_geometry(affine: np.ndarray, slice_index: int = 0):
    """
    Extract DICOM geometry parameters from NIfTI affine matrix.

    Args:
        affine: 4x4 affine transformation matrix from NIfTI
        slice_index: Index of current slice (for ImagePositionPatient)

    Returns:
        Tuple of (pixel_spacing, slice_thickness, orientation, position)
    """
    # Pixel spacing (in-plane resolution)
    pixel_spacing = [
        float(np.linalg.norm(affine[:3, 1])),  # Row spacing
        float(np.linalg.norm(affine[:3, 0]))   # Column spacing
    ]

    # Slice thickness
    slice_thickness = float(np.linalg.norm(affine[:3, 2]))

    # Image orientation (direction cosines for row and column)
    row_cosine = affine[:3, 1] / pixel_spacing[0]
    col_cosine = affine[:3, 0] / pixel_spacing[1]
    orientation = row_cosine.tolist() + col_cosine.tolist()

    # Image position for this slice
    slice_offset = affine[:3, 2] * slice_index
    position = (affine[:3, 3] + slice_offset).tolist()

    return pixel_spacing, slice_thickness, orientation, position


# ==================== NIfTI to DICOM MR Series ====================

def nifti_to_dicom_series(
    nifti_path: str,
    patient_id: str,
    modality_name: str,
    study_uid: str,
    series_uid: str,
    frame_of_reference_uid: str,
    series_number: int,
    output_dir: str
) -> list[str]:
    """
    Convert a single NIfTI modality to DICOM series.

    Args:
        nifti_path: Path to NIfTI file
        patient_id: Patient identifier
        modality_name: Modality name (t1n, t1c, t2w, t2f)
        study_uid: Study Instance UID
        series_uid: Series Instance UID
        frame_of_reference_uid: Frame of Reference UID (must be same for all series)
        series_number: Series number (1-4)
        output_dir: Directory to save DICOM files

    Returns:
        List of paths to created DICOM files
    """
    # Load NIfTI
    nifti_img = nib.load(nifti_path)
    data = nifti_img.get_fdata()
    affine = nifti_img.affine

    # Normalize data to uint16 range for DICOM
    data_min = data.min()
    data_max = data.max()
    if data_max > data_min:
        data_normalized = ((data - data_min) / (data_max - data_min) * 4095).astype(np.uint16)
    else:
        data_normalized = data.astype(np.uint16)

    os.makedirs(output_dir, exist_ok=True)

    # Modality descriptions
    modality_descriptions = {
        "t1n": "T1-weighted",
        "t1c": "T1-weighted with contrast",
        "t2w": "T2-weighted",
        "t2f": "FLAIR"
    }
    series_description = modality_descriptions.get(modality_name, modality_name.upper())

    # Create DICOM files (one per slice)
    dicom_files = []
    num_slices = data_normalized.shape[2]

    for slice_idx in range(num_slices):
        # Extract geometry for this slice
        pixel_spacing, slice_thickness, orientation, position = extract_dicom_geometry(
            affine, slice_idx
        )

        # Create DICOM dataset
        file_meta = pydicom.dataset.FileMetaDataset()
        file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.4"  # MR Image Storage
        file_meta.MediaStorageSOPInstanceUID = generate_uid()
        file_meta.TransferSyntaxUID = ImplicitVRLittleEndian
        file_meta.ImplementationClassUID = generate_uid()

        ds = FileDataset(
            "",  # filename (positional argument)
            {},  # dataset (positional argument)
            file_meta=file_meta,
            preamble=b"\0" * 128
        )

        # Patient module
        ds.PatientName = patient_id
        ds.PatientID = patient_id
        ds.PatientBirthDate = ""
        ds.PatientSex = ""

        # Study module
        ds.StudyInstanceUID = study_uid
        ds.StudyDate = datetime.now().strftime("%Y%m%d")
        ds.StudyTime = datetime.now().strftime("%H%M%S")
        # StudyID has max length 16 (VR: SH), truncate if needed
        ds.StudyID = patient_id[:16] if len(patient_id) > 16 else patient_id
        ds.AccessionNumber = ""
        ds.ReferringPhysicianName = ""

        # Series module
        ds.SeriesInstanceUID = series_uid
        ds.SeriesNumber = series_number
        # SeriesDescription has max length 64 (VR: LO), but keep it short
        ds.SeriesDescription = series_description[:64] if len(series_description) > 64 else series_description
        ds.Modality = "MR"

        # Frame of Reference
        ds.FrameOfReferenceUID = frame_of_reference_uid
        ds.PositionReferenceIndicator = ""

        # Image module
        ds.InstanceNumber = slice_idx + 1
        ds.ImagePositionPatient = [f"{x:.6f}" for x in position]
        ds.ImageOrientationPatient = [f"{x:.6f}" for x in orientation]
        ds.SliceThickness = f"{slice_thickness:.6f}"
        ds.PixelSpacing = [f"{x:.6f}" for x in pixel_spacing]

        # Image pixel module
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.Rows = data_normalized.shape[0]
        ds.Columns = data_normalized.shape[1]
        ds.BitsAllocated = 16
        ds.BitsStored = 12
        ds.HighBit = 11
        ds.PixelRepresentation = 0

        # Pixel data
        ds.PixelData = data_normalized[:, :, slice_idx].tobytes()

        # SOP Common module
        ds.SOPClassUID = file_meta.MediaStorageSOPClassUID
        ds.SOPInstanceUID = file_meta.MediaStorageSOPInstanceUID

        # Save DICOM file
        filename = f"series_{series_number}_{modality_name}_slice_{slice_idx:04d}.dcm"
        filepath = os.path.join(output_dir, filename)
        ds.save_as(filepath, write_like_original=False)
        dicom_files.append(filepath)

    return dicom_files


# ==================== DICOM Segmentation ====================

def create_dicom_seg(
    seg_nifti_path: str,
    patient_id: str,
    study_uid: str,
    frame_of_reference_uid: str,
    reference_dicom_dir: str,
    output_path: str
) -> str:
    """
    Convert segmentation NIfTI to DICOM SEG with color-coded segments.

    Segments:
    - Label 1 (ET) → Red [255, 0, 0]
    - Label 2 (SNFH) → Yellow [255, 255, 0]
    - Label 3 (NETC) → Green [0, 255, 0]
    - Label 4 (RC) → Blue [0, 0, 255]

    Args:
        seg_nifti_path: Path to segmentation NIfTI file
        patient_id: Patient identifier
        study_uid: Study Instance UID
        frame_of_reference_uid: Frame of Reference UID (must match MR series)
        reference_dicom_dir: Directory containing reference DICOM series
        output_path: Path to save DICOM SEG file

    Returns:
        Path to created DICOM SEG file
    """
    # Load segmentation NIfTI
    seg_nifti = nib.load(seg_nifti_path)
    seg_data = seg_nifti.get_fdata().astype(np.uint8)

    # Load reference DICOM series (use first modality)
    reference_dicoms = []
    for f in sorted(os.listdir(reference_dicom_dir)):
        if f.endswith('.dcm') and 'series_1' in f:
            reference_dicoms.append(pydicom.dcmread(os.path.join(reference_dicom_dir, f)))

    if not reference_dicoms:
        raise ValueError(f"No reference DICOM files found in {reference_dicom_dir}")

    # Define segments with colors
    segment_descriptions = [
        SegmentDescription(
            segment_number=1,
            segment_label="ET",
            segmented_property_category=CodedConcept("85756007", "SCT", "Tissue"),
            segmented_property_type=CodedConcept("86049000", "SCT", "Neoplasm"),
            algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
            algorithm_identification=hd.AlgorithmIdentificationSequence(
                name="Swin-UNETR",
                version="1.0",
                family=CodedConcept("126105", "DCM", "Artificial Intelligence")
            ),
            tracking_uid=generate_uid(),
            tracking_id="ET_Segment"
        ),
        SegmentDescription(
            segment_number=2,
            segment_label="SNFH",
            segmented_property_category=CodedConcept("85756007", "SCT", "Tissue"),
            segmented_property_type=CodedConcept("86049000", "SCT", "Neoplasm"),
            algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
            algorithm_identification=hd.AlgorithmIdentificationSequence(
                name="Swin-UNETR",
                version="1.0",
                family=CodedConcept("126105", "DCM", "Artificial Intelligence")
            ),
            tracking_uid=generate_uid(),
            tracking_id="SNFH_Segment"
        ),
        SegmentDescription(
            segment_number=3,
            segment_label="NETC",
            segmented_property_category=CodedConcept("85756007", "SCT", "Tissue"),
            segmented_property_type=CodedConcept("86049000", "SCT", "Neoplasm"),
            algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
            algorithm_identification=hd.AlgorithmIdentificationSequence(
                name="Swin-UNETR",
                version="1.0",
                family=CodedConcept("126105", "DCM", "Artificial Intelligence")
            ),
            tracking_uid=generate_uid(),
            tracking_id="NETC_Segment"
        ),
        SegmentDescription(
            segment_number=4,
            segment_label="RC",
            segmented_property_category=CodedConcept("85756007", "SCT", "Tissue"),
            segmented_property_type=CodedConcept("86049000", "SCT", "Neoplasm"),
            algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
            algorithm_identification=hd.AlgorithmIdentificationSequence(
                name="Swin-UNETR",
                version="1.0",
                family=CodedConcept("126105", "DCM", "Artificial Intelligence")
            ),
            tracking_uid=generate_uid(),
            tracking_id="RC_Segment"
        ),
    ]

    # Prepare segmentation array (separate binary mask for each segment)
    # highdicom expects (rows, cols, slices, segments)
    num_segments = 4
    seg_array = np.zeros(
        (seg_data.shape[0], seg_data.shape[1], seg_data.shape[2], num_segments),
        dtype=bool
    )

    # Extract each label into separate binary mask
    for seg_idx in range(num_segments):
        label_value = seg_idx + 1
        seg_array[:, :, :, seg_idx] = (seg_data == label_value)

    # Create DICOM SEG
    seg_dataset = Segmentation(
        source_images=reference_dicoms,
        pixel_array=seg_array,
        segmentation_type=hd.seg.SegmentationTypeValues.BINARY,
        segment_descriptions=segment_descriptions,
        series_instance_uid=generate_series_uid(patient_id, 999),  # Use 999 for seg series
        series_number=999,
        sop_instance_uid=generate_uid(),
        instance_number=1,
        manufacturer="BraTS Segmentation Pipeline",
        manufacturer_model_name="Swin-UNETR",
        software_versions="1.0",
        device_serial_number="001"
    )

    # Manually set recommended colors (highdicom doesn't expose this directly)
    # We need to modify the SegmentSequence after creation
    colors = [
        [255, 0, 0],    # ET - Red
        [255, 255, 0],  # SNFH - Yellow
        [0, 255, 0],    # NETC - Green
        [0, 0, 255]     # RC - Blue
    ]

    for idx, segment in enumerate(seg_dataset.SegmentSequence):
        segment.RecommendedDisplayCIELabValue = colors[idx]  # RGB values

    # Save DICOM SEG
    seg_dataset.save_as(output_path)

    return output_path


# ==================== Main Converter ====================

def convert_patient_to_dicom(
    patient_id: str,
    data_dirs: list[str],
    output_cache_dir: str
) -> dict:
    """
    Main orchestrator: Convert all NIfTI files for a patient to DICOM.

    Searches for patient folder across multiple data directories,
    converts 4 MR modalities + segmentation to DICOM format.

    Args:
        patient_id: Patient identifier (e.g., "BraTS-GLI-00005-100")
        data_dirs: List of directories to search for patient data
        output_cache_dir: Directory to cache converted DICOM files

    Returns:
        Dictionary with conversion results:
        {
            "patient_id": str,
            "study_uid": str,
            "dicom_dir": str,
            "series_count": int,
            "has_segmentation": bool
        }
    """
    # Find patient directory
    patient_dir = None
    for data_dir in data_dirs:
        potential_path = os.path.join(data_dir, patient_id)
        if os.path.exists(potential_path):
            patient_dir = potential_path
            break

    if patient_dir is None:
        raise FileNotFoundError(f"Patient {patient_id} not found in any data directory")

    # Find NIfTI files
    modalities = ["t1n", "t1c", "t2w", "t2f"]
    nifti_paths = {}

    for modality in modalities:
        pattern = f"{patient_id}-{modality}.nii.gz"
        path = os.path.join(patient_dir, pattern)
        if os.path.exists(path):
            nifti_paths[modality] = path
        else:
            raise FileNotFoundError(f"Missing {modality} for patient {patient_id}")

    # Check for segmentation
    seg_path = os.path.join(patient_dir, f"{patient_id}-seg.nii.gz")
    has_seg = os.path.exists(seg_path)

    # Create output directory
    patient_output_dir = os.path.join(output_cache_dir, patient_id)
    os.makedirs(patient_output_dir, exist_ok=True)

    # Generate UIDs (deterministic)
    study_uid = generate_study_uid(patient_id)
    frame_of_reference_uid = generate_frame_of_reference_uid(patient_id)

    # Convert each modality
    print(f"Converting patient {patient_id}...")

    for idx, (modality, nifti_path) in enumerate(nifti_paths.items(), start=1):
        series_uid = generate_series_uid(patient_id, idx)
        print(f"  Converting {modality}...")

        nifti_to_dicom_series(
            nifti_path=nifti_path,
            patient_id=patient_id,
            modality_name=modality,
            study_uid=study_uid,
            series_uid=series_uid,
            frame_of_reference_uid=frame_of_reference_uid,
            series_number=idx,
            output_dir=patient_output_dir
        )

    # Convert segmentation if exists
    if has_seg:
        print(f"  Converting segmentation...")
        seg_output_path = os.path.join(patient_output_dir, "segmentation.dcm")
        try:
            create_dicom_seg(
                seg_nifti_path=seg_path,
                patient_id=patient_id,
                study_uid=study_uid,
                frame_of_reference_uid=frame_of_reference_uid,
                reference_dicom_dir=patient_output_dir,
                output_path=seg_output_path
            )
        except Exception as e:
            print(f"  WARNING: Segmentation conversion failed: {e}")
            print(f"  Continuing without segmentation...")
            has_seg = False  # Mark as no segmentation since it failed

    print(f"✓ Conversion complete for {patient_id}")

    return {
        "patient_id": patient_id,
        "study_uid": study_uid,
        "dicom_dir": patient_output_dir,
        "series_count": len(modalities) + (1 if has_seg else 0),
        "has_segmentation": has_seg
    }
