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

# def nifti_to_dicom_series(
#     nifti_path: str,
#     patient_id: str,
#     modality_name: str,
#     study_uid: str,
#     series_uid: str,
#     frame_of_reference_uid: str,
#     series_number: int,
#     output_dir: str
# ) -> list[str]:
#     """
#     Convert a single NIfTI modality to DICOM series.

#     Args:
#         nifti_path: Path to NIfTI file
#         patient_id: Patient identifier
#         modality_name: Modality name (t1n, t1c, t2w, t2f)
#         study_uid: Study Instance UID
#         series_uid: Series Instance UID
#         frame_of_reference_uid: Frame of Reference UID (must be same for all series)
#         series_number: Series number (1-4)
#         output_dir: Directory to save DICOM files

#     Returns:
#         List of paths to created DICOM files
#     """
#     # Load NIfTI
#     nifti_img = nib.load(nifti_path)
#     data = nifti_img.get_fdata()
#     affine = nifti_img.affine

#     # Normalize data to uint16 range for DICOM
#     data_min = data.min()
#     data_max = data.max()
#     if data_max > data_min:
#         data_normalized = ((data - data_min) / (data_max - data_min) * 4095).astype(np.uint16)
#     else:
#         data_normalized = data.astype(np.uint16)

#     os.makedirs(output_dir, exist_ok=True)

#     # Modality descriptions
#     modality_descriptions = {
#         "t1n": "T1-weighted",
#         "t1c": "T1-weighted with contrast",
#         "t2w": "T2-weighted",
#         "t2f": "FLAIR"
#     }
#     series_description = modality_descriptions.get(modality_name, modality_name.upper())

#     # Create DICOM files (one per slice)
#     dicom_files = []
#     num_slices = data_normalized.shape[2]

#     for slice_idx in range(num_slices):
#         # Extract geometry for this slice
#         pixel_spacing, slice_thickness, orientation, position = extract_dicom_geometry(
#             affine, slice_idx
#         )

#         filename = f"series_{series_number}_{modality_name}_slice_{slice_idx:04d}.dcm"

#         # Create DICOM dataset
#         file_meta = pydicom.dataset.FileMetaDataset()
#         file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.4"  # MR Image Storage
#         file_meta.MediaStorageSOPInstanceUID = generate_uid()
#         file_meta.TransferSyntaxUID = ImplicitVRLittleEndian
#         file_meta.ImplementationClassUID = generate_uid()

#         # IMPORTANT: Explicitly set Transfer Syntax
#         file_meta.TransferSyntaxUID = ImplicitVRLittleEndian

#         ds = FileDataset(
#             # "",  # filename (positional argument)
#             filename,
#             {},  # dataset (positional argument)
#             file_meta=file_meta,
#             preamble=b"\0" * 128 # Orthanc requires this preamble!
#         )

#         ds.is_little_endian = True
#         ds.is_implicit_VR = True

#         # Patient module
#         ds.PatientName = patient_id
#         ds.PatientID = patient_id
#         ds.PatientBirthDate = ""
#         ds.PatientSex = ""

#         # Study module
#         ds.StudyInstanceUID = study_uid
#         ds.StudyDate = datetime.now().strftime("%Y%m%d")
#         ds.StudyTime = datetime.now().strftime("%H%M%S")
#         # StudyID has max length 16 (VR: SH), truncate if needed
#         ds.StudyID = patient_id[:16] if len(patient_id) > 16 else patient_id
#         ds.AccessionNumber = ""
#         ds.ReferringPhysicianName = ""

#         # Series module
#         ds.SeriesInstanceUID = series_uid
#         ds.SeriesNumber = series_number
#         # SeriesDescription has max length 64 (VR: LO), but keep it short
#         ds.SeriesDescription = series_description[:64] if len(series_description) > 64 else series_description
#         ds.Modality = "MR"

#         # Frame of Reference
#         ds.FrameOfReferenceUID = frame_of_reference_uid
#         ds.PositionReferenceIndicator = ""

#         # Image module
#         ds.InstanceNumber = slice_idx + 1
#         ds.ImagePositionPatient = [f"{x:.6f}" for x in position]
#         ds.ImageOrientationPatient = [f"{x:.6f}" for x in orientation]
#         ds.SliceThickness = f"{slice_thickness:.6f}"
#         ds.PixelSpacing = [f"{x:.6f}" for x in pixel_spacing]

#         # Image pixel module
#         ds.SamplesPerPixel = 1
#         ds.PhotometricInterpretation = "MONOCHROME2"
#         ds.Rows = data_normalized.shape[0]
#         ds.Columns = data_normalized.shape[1]
#         ds.BitsAllocated = 16
#         ds.BitsStored = 12
#         ds.HighBit = 11
#         ds.PixelRepresentation = 0

#         # Pixel data
#         ds.PixelData = data_normalized[:, :, slice_idx].tobytes()

#         # SOP Common module
#         ds.SOPClassUID = file_meta.MediaStorageSOPClassUID
#         ds.SOPInstanceUID = file_meta.MediaStorageSOPInstanceUID

#         # Save DICOM file
#         filepath = os.path.join(output_dir, filename)
#         ds.save_as(filepath, write_like_original=False)
#         dicom_files.append(filepath)

#     return dicom_files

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
    """
    # Load NIfTI
    nifti_img = nib.load(nifti_path)
    data = nifti_img.get_fdata()
    affine = nifti_img.affine
    
    # --- GEOMETRY CALCULATION (Done ONCE per series) ---
    # NIfTI affine columns: 0=x (Row), 1=y (Column), 2=z (Slice)
    
    # 1. Orientation (IOP)
    # Direction of the Row (x-axis) -> Affine Col 0
    r_vec = affine[:3, 0]
    # Direction of the Column (y-axis) -> Affine Col 1
    c_vec = affine[:3, 1]
    
    # Normalize vectors
    r_norm = np.linalg.norm(r_vec)
    c_norm = np.linalg.norm(c_vec)
    
    r_cos = r_vec / r_norm
    c_cos = c_vec / c_norm
    
    orientation = r_cos.tolist() + c_cos.tolist() # ImageOrientationPatient
    
    # 2. Spacing (PixelSpacing)
    # DICOM PixelSpacing is [RowSpacing (between rows, i.e. Y-dim), ColSpacing (between cols, i.e. X-dim)]
    # This corresponds to magnitude of Col 1 (Y) and Col 0 (X)
    pixel_spacing = [float(c_norm), float(r_norm)]
    
    # 3. Slice Thickness & Step
    s_vec = affine[:3, 2] # Vector for one slice step
    slice_thickness = float(np.linalg.norm(s_vec))
    
    # 4. Origin (Position of first voxel 0,0,0)
    origin = affine[:3, 3]

    # --- DATA NORMALIZATION ---
    data_min = data.min()
    data_max = data.max()
    if data_max > data_min:
        data_normalized = ((data - data_min) / (data_max - data_min) * 4095).astype(np.uint16)
    else:
        data_normalized = data.astype(np.uint16)

    os.makedirs(output_dir, exist_ok=True)

    modality_descriptions = {
        "t1n": "T1-weighted",
        "t1c": "T1-weighted with contrast",
        "t2w": "T2-weighted",
        "t2f": "FLAIR"
    }
    series_description = modality_descriptions.get(modality_name, modality_name.upper())

    # Create DICOM files
    dicom_files = []
    num_slices = data_normalized.shape[2]

    for slice_idx in range(num_slices):
        # Calculate EXACT position for this slice using linear algebra
        # Position = Origin + (SliceIndex * SliceVector)
        position = origin + (s_vec * slice_idx)

        filename = f"series_{series_number}_{modality_name}_slice_{slice_idx:04d}.dcm"

        # Create DICOM dataset
        file_meta = pydicom.dataset.FileMetaDataset()
        file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.4"  # MR Image Storage
        file_meta.MediaStorageSOPInstanceUID = generate_uid()
        file_meta.TransferSyntaxUID = ImplicitVRLittleEndian
        file_meta.ImplementationClassUID = generate_uid()

        ds = FileDataset(
            filename,
            {}, 
            file_meta=file_meta,
            preamble=b"\0" * 128
        )

        ds.is_little_endian = True
        ds.is_implicit_VR = True

        # Patient / Study / Series
        # ds.PatientName = patient_id
        ds.PatientName = f"{patient_id}^"
        ds.PatientID = patient_id
        ds.PatientBirthDate = ""
        ds.PatientSex = ""
        ds.StudyInstanceUID = study_uid
        ds.StudyDate = datetime.now().strftime("%Y%m%d")
        ds.StudyTime = datetime.now().strftime("%H%M%S")
        ds.StudyID = patient_id[:16]
        ds.AccessionNumber = ""
        
        ds.SeriesInstanceUID = series_uid
        ds.SeriesNumber = series_number
        ds.SeriesDescription = series_description
        ds.Modality = "MR"

        # Geometry - CRITICAL FOR OHIF
        ds.FrameOfReferenceUID = frame_of_reference_uid
        ds.InstanceNumber = slice_idx + 1
        
        # Use formatting to ensure precision consistency in string representation
        ds.ImagePositionPatient = [f"{x:.6f}" for x in position]
        ds.ImageOrientationPatient = [f"{x:.6f}" for x in orientation]
        ds.SliceThickness = f"{slice_thickness:.6f}"
        ds.PixelSpacing = [f"{x:.6f}" for x in pixel_spacing]

        # Pixel Data
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.Rows = data_normalized.shape[0]
        ds.Columns = data_normalized.shape[1]
        ds.BitsAllocated = 16
        ds.BitsStored = 12
        ds.HighBit = 11
        ds.PixelRepresentation = 0
        ds.PixelData = data_normalized[:, :, slice_idx].tobytes()

        # Save
        ds.SOPClassUID = file_meta.MediaStorageSOPClassUID
        ds.SOPInstanceUID = file_meta.MediaStorageSOPInstanceUID
        
        filepath = os.path.join(output_dir, filename)
        ds.save_as(filepath, write_like_original=False)
        dicom_files.append(filepath)

    return dicom_files
# ==================== DICOM Segmentation ====================

# def create_dicom_seg(
#     seg_nifti_path: str,
#     patient_id: str,
#     study_uid: str,
#     frame_of_reference_uid: str,
#     reference_dicom_dir: str,
#     output_path: str
# ) -> str:
#     import highdicom as hd
#     from highdicom.seg import Segmentation, SegmentDescription
#     from highdicom.sr import CodedConcept

#     # 1. Load and Preprocess Segmentation Data
#     seg_nifti = nib.load(seg_nifti_path)
#     seg_data = seg_nifti.get_fdata().astype(np.uint8)

#     # NIfTI is (X, Y, Z). Transpose to (Z, Y, X) to match DICOM stacking.
#     # Result shape: (Slices, Rows, Cols)
#     seg_data = np.transpose(seg_data, (2, 0, 1)) 

#     # 2. Load and SORT Reference DICOMs
#     reference_dicoms = []
#     for f in os.listdir(reference_dicom_dir):
#         if f.endswith('.dcm') and 'series_1' in f: 
#             dcm = pydicom.dcmread(os.path.join(reference_dicom_dir, f))
#             reference_dicoms.append(dcm)

#     if not reference_dicoms:
#         raise ValueError(f"No reference DICOM files found in {reference_dicom_dir}")

#     # Sort by ImagePositionPatient Z-coordinate
#     reference_dicoms.sort(key=lambda x: float(x.ImagePositionPatient[2]))

#     # 3. Define Segments
#     descriptions = []
#     mask_list = []
    
#     # Definitions: Label Value, Name, RGB Color (0-255)
#     segments_info = [
#         (1, "ET",   [255, 0, 0]),    # Red
#         (2, "SNFH", [255, 255, 0]),  # Yellow
#         (3, "NETC", [0, 255, 0]),    # Green
#         (4, "RC",   [0, 0, 255])     # Blue
#     ]
    
#     for label_idx, label_name, rgb_color in segments_info:
#         # Create boolean mask for this label: Shape (Slices, Rows, Cols)
#         mask = (seg_data == label_idx)
        
#         # Only add segment if it exists in the image
#         if not np.any(mask):
#             continue
            
#         mask_list.append(mask)
        
#         # Convert RGB to CIELab using HighDicom (requires v0.23+)
#         # Unpack the list into r, g, b arguments
#         cie_lab = hd.color.CIELabColor.from_rgb(*rgb_color)

#         # Create Description
#         desc = SegmentDescription(
#             segment_number=len(mask_list), 
#             segment_label=label_name,
#             segmented_property_category=CodedConcept("85756007", "SCT", "Tissue"),
#             segmented_property_type=CodedConcept("86049000", "SCT", "Neoplasm"),
#             algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
#             algorithm_identification=hd.AlgorithmIdentificationSequence(
#                 name="Swin-UNETR",
#                 version="1.0",
#                 family=CodedConcept("126105", "DCM", "Artificial Intelligence")
#             ),
#             tracking_uid=generate_uid(),
#             tracking_id=f"{label_name}_Seg"
#         )
#         desc.RecommendedDisplayCIELabValue = cie_lab.value
#         descriptions.append(desc)

#     if not descriptions:
#         print("Warning: Segmentation mask is empty (no labels found).")
#         return None

#     # 4. Create Segmentation Object
#     # CRITICAL FIX: Flatten the masks into a single 3D array (Frames, Rows, Cols)
#     # np.concatenate along axis 0 creates (Num_Segments * Num_Slices, Rows, Cols)
#     pixel_array = np.concatenate(mask_list, axis=0)

#     seg_dataset = Segmentation(
#         source_images=reference_dicoms,
#         pixel_array=pixel_array,
#         segmentation_type=hd.seg.SegmentationTypeValues.BINARY,
#         segment_descriptions=descriptions,
#         series_instance_uid=generate_series_uid(patient_id, 999),
#         series_number=999,
#         sop_instance_uid=generate_uid(),
#         instance_number=1,
#         manufacturer="BraTS AI",
#         manufacturer_model_name="Swin-UNETR",
#         software_versions="1.0",
#         device_serial_number="001"
#     )

#     seg_dataset.save_as(output_path)
#     return output_path

# def create_dicom_seg(
#     seg_nifti_path: str,
#     patient_id: str,
#     study_uid: str,
#     frame_of_reference_uid: str,
#     reference_dicom_dir: str,
#     output_path: str
# ) -> str:
#     import highdicom as hd
#     from highdicom.seg import Segmentation, SegmentDescription
#     from highdicom.sr import CodedConcept

#     # 1. Load and Preprocess Segmentation Data
#     seg_nifti = nib.load(seg_nifti_path)
#     # Cast to uint8 to save memory
#     seg_data = seg_nifti.get_fdata().astype(np.uint8)

#     # DEBUG: Print original shapes
#     print(f"  [DEBUG] Seg NIfTI Shape: {seg_data.shape}")

#     # Handle Dimension Transpose
#     # If inference saved as (Depth, Height, Width) [155, 240, 240], but DICOM needs (Z, Y, X)
#     # We need to ensure the Slice dimension is axis 0 for the logic below.
#     # Standard NIfTI is (X, Y, Z). We transposed (2, 0, 1) assuming standard NIfTI.
#     # Let's check matching later.
#     seg_data_transposed = np.transpose(seg_data, (2, 0, 1)) 
#     print(f"  [DEBUG] Seg Transposed Shape (Z, Y, X candidate): {seg_data_transposed.shape}")

#     # 2. Load Reference DICOMs
#     reference_dicoms = []
#     for f in os.listdir(reference_dicom_dir):
#         if f.endswith('.dcm') and 'series_1' in f: 
#             dcm = pydicom.dcmread(os.path.join(reference_dicom_dir, f))
#             reference_dicoms.append(dcm)

#     if not reference_dicoms:
#         raise ValueError(f"No reference DICOM files found in {reference_dicom_dir}")

#     # Sort by ImagePositionPatient Z-coordinate
#     reference_dicoms.sort(key=lambda x: float(x.ImagePositionPatient[2]))
    
#     print(f"  [DEBUG] Number of Reference DICOMs: {len(reference_dicoms)}")

#     # CRITICAL SHAPE CHECK
#     # The first dimension of seg_data_transposed MUST match len(reference_dicoms)
#     if seg_data_transposed.shape[0] != len(reference_dicoms):
#         print("  [ERROR] Shape Mismatch Detected!")
#         print(f"  Segmentation Z-slices: {seg_data_transposed.shape[0]}")
#         print(f"  Reference DICOM count: {len(reference_dicoms)}")
        
#         # Try finding the correct axis
#         if seg_data.shape[0] == len(reference_dicoms):
#             print("  [FIX] Found match on Axis 0. Using simple transpose.")
#             # If original was (Z, Y, X), we keep it as (Z, Y, X)
#             seg_data_transposed = seg_data
#         elif seg_data.shape[1] == len(reference_dicoms):
#              print("  [FIX] Found match on Axis 1.")
#              seg_data_transposed = np.transpose(seg_data, (1, 0, 2)) # Adjust as needed
#         else:
#             print("  [FATAL] No axis matches the reference DICOM count. Inference output likely cropped or resized.")
#             return None

#     # 3. Define Segments
#     descriptions = []
#     mask_list = []
    
#     segments_info = [
#         (1, "ET",   (53.24, 80.09, 67.20)),    # Red
#         (2, "SNFH", (97.14, -21.55, 94.48)),   # Yellow
#         (3, "NETC", (87.74, -86.18, 83.18)),   # Green
#         (4, "RC",   (32.30, 79.19, -107.86))   # Blue
#     ]
    
#     for label_idx, label_name, (l, a, b) in segments_info:
#         # Create boolean mask
#         mask = (seg_data_transposed == label_idx)
        
#         if not np.any(mask):
#             continue
            
#         mask_list.append(mask)
#         cie_lab = hd.color.CIELabColor(l, a, b)

#         desc = SegmentDescription(
#             segment_number=len(mask_list), 
#             segment_label=label_name,
#             segmented_property_category=CodedConcept("85756007", "SCT", "Tissue"),
#             segmented_property_type=CodedConcept("86049000", "SCT", "Neoplasm"),
#             algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
#             algorithm_identification=hd.AlgorithmIdentificationSequence(
#                 name="Swin-UNETR",
#                 version="1.0",
#                 family=CodedConcept("126105", "DCM", "Artificial Intelligence")
#             ),
#             tracking_uid=generate_uid(),
#             tracking_id=f"{label_name}_Seg"
#         )
#         # FIX: Convert tuple to list to satisfy Pydicom validation
#         desc.RecommendedDisplayCIELabValue = list(cie_lab.value)
#         descriptions.append(desc)

#     if not descriptions:
#         print("Warning: Segmentation mask is empty.")
#         return None

#     # 4. Create Segmentation Object
#     print(f"  [DEBUG] Creating SEG with {len(mask_list)} segments...")
#     pixel_array = np.concatenate(mask_list, axis=0)
#     print(f"  [DEBUG] Final Pixel Array Shape: {pixel_array.shape}")
    
#     tiled_source_images = reference_dicoms * len(mask_list)

#     seg_dataset = Segmentation(
#         # source_images=reference_dicoms,
#         source_images=tiled_source_images,
#         pixel_array=pixel_array,
#         segmentation_type=hd.seg.SegmentationTypeValues.BINARY,
#         segment_descriptions=descriptions,
#         series_instance_uid=generate_series_uid(patient_id, 999),
#         series_number=999,
#         sop_instance_uid=generate_uid(),
#         instance_number=1,
#         manufacturer="BraTS AI",
#         manufacturer_model_name="Swin-UNETR",
#         software_versions="1.0",
#         device_serial_number="001"
#     )

#     seg_dataset.save_as(output_path)
#     return output_path

def create_dicom_seg(
    seg_nifti_path: str,
    patient_id: str,
    study_uid: str,
    frame_of_reference_uid: str,
    reference_dicom_dir: str,
    output_path: str  # Note: This arg is kept for compatibility but we will derive filenames from it
) -> str:
    import highdicom as hd
    from highdicom.seg import Segmentation, SegmentDescription
    from highdicom.sr import CodedConcept

    # 1. Load and Preprocess Segmentation Data
    seg_nifti = nib.load(seg_nifti_path)
    # Ensure data is uint8 to save memory
    seg_data = seg_nifti.get_fdata().astype(np.uint8)

    # NIfTI is (X, Y, Z). Transpose to (Z, Y, X) for DICOM stacking.
    # Result shape: (Slices, Rows, Cols)
    seg_data = np.transpose(seg_data, (2, 0, 1)) 

    # 2. Load and SORT Reference DICOMs
    reference_dicoms = []
    for f in os.listdir(reference_dicom_dir):
        if f.endswith('.dcm') and 'series_1' in f: 
            dcm = pydicom.dcmread(os.path.join(reference_dicom_dir, f))
            reference_dicoms.append(dcm)

    if not reference_dicoms:
        raise ValueError(f"No reference DICOM files found in {reference_dicom_dir}")

    # Sort by ImagePositionPatient Z-coordinate
    reference_dicoms.sort(key=lambda x: float(x.ImagePositionPatient[2]))
    
    # 3. Define Segments Info (Label, Name, Color)
    segments_info = [
        (1, "ET",   (53.24, 80.09, 67.20)),    # Red
        (2, "SNFH", (97.14, -21.55, 94.48)),   # Yellow
        (3, "NETC", (87.74, -86.18, 83.18)),   # Green
        (4, "RC",   (32.30, 79.19, -107.86))   # Blue
    ]
    
    output_dir = os.path.dirname(output_path)
    created_files = []

    # 4. Generate ONE Segmentation file PER Class
    # This avoids ambiguity and shape mismatch errors completely.
    for label_idx, label_name, (l, a, b) in segments_info:
        
        # Create boolean mask for this label: Shape (Slices, Rows, Cols)
        mask = (seg_data == label_idx)
        
        # Skip if empty
        if not np.any(mask):
            print(f"  [INFO] Skipping empty segment: {label_name}")
            continue
            
        print(f"  [INFO] Creating segmentation for: {label_name}")

        # Define Description
        cie_lab = hd.color.CIELabColor(l, a, b)
        desc = SegmentDescription(
            segment_number=1, # Always 1 because it's the only segment in this file
            segment_label=label_name,
            segmented_property_category=CodedConcept("85756007", "SCT", "Tissue"),
            segmented_property_type=CodedConcept("86049000", "SCT", "Neoplasm"),
            algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
            algorithm_identification=hd.AlgorithmIdentificationSequence(
                name="Swin-UNETR",
                version="1.0",
                family=CodedConcept("126105", "DCM", "Artificial Intelligence")
            ),
            tracking_uid=generate_uid(),
            tracking_id=f"{label_name}_Seg"
        )
        desc.RecommendedDisplayCIELabValue = list(cie_lab.value)

        # Create Segmentation Object
        # Note: We pass the FULL mask stack and FULL reference list.
        # Since it's 1 segment, lengths match perfectly (182 vs 182).
        seg_dataset = Segmentation(
            source_images=reference_dicoms,
            pixel_array=mask, # Shape: (Slices, Rows, Cols) - treated as frames
            segmentation_type=hd.seg.SegmentationTypeValues.BINARY,
            segment_descriptions=[desc],
            series_instance_uid=generate_series_uid(patient_id, 999 + label_idx),
            series_number=999 + label_idx,
            sop_instance_uid=generate_uid(),
            instance_number=1,
            manufacturer="BraTS AI",
            manufacturer_model_name="Swin-UNETR",
            software_versions="1.0",
            device_serial_number="001"
        )
        
        # Save file (e.g., segmentation_ET.dcm)
        filename = f"segmentation_{label_name}.dcm"
        file_path = os.path.join(output_dir, filename)
        seg_dataset.save_as(file_path)
        created_files.append(file_path)

    if not created_files:
        print("Warning: No non-empty segments found.")
        return None

    return created_files[0] # Return one path to satisfy caller, though multiple exist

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
