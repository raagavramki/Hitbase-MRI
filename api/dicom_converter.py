"""
DICOM Converter - NIfTI to DICOM conversion for BraTS MRI data

This module converts BraTS NIfTI files (4 MR modalities + segmentation) to DICOM format
for visualization in OHIF viewer via Orthanc PACS.

Key functions:
- nifti_to_dicom_series: Convert single NIfTI modality to DICOM series
- create_dicom_seg: Convert a segmentation NIfTI to one DICOM SEG object
- convert_patient_to_dicom: Main orchestrator for full patient conversion

Geometry
--------
NIfTI world coordinates are RAS+ (x to patient Right, y to Anterior, z to Superior).
DICOM patient coordinates are LPS+ (x to Left, y to Posterior, z to Superior). The two
differ by a sign flip of x and y. Every volume is first reoriented to the closest
RAS voxel order using its own affine, then written as standard axial slices:

- pixel columns increase toward the patient's Left   (ImageOrientationPatient row vector)
- pixel rows increase toward the patient's Posterior (ImageOrientationPatient column vector)
- slices are ordered Inferior to Superior

so a viewer shows the usual radiological layout (patient Right on screen left, Anterior
up) and its orientation markers agree with the pixels. `axial_frames_and_geometry` is the
single place where this mapping is defined; the MR series and the DICOM SEG both use it.

Research prototype: the output is not validated for clinical use.
"""

import os
import hashlib
from datetime import datetime

import numpy as np
import nibabel as nib
import pydicom
from pydicom.dataset import FileDataset
from pydicom.uid import ImplicitVRLittleEndian, PYDICOM_IMPLEMENTATION_UID
import highdicom as hd
from highdicom.seg import Segmentation, SegmentDescription
from highdicom.sr import CodedConcept


# pydicom 3 derives the encoding from the Transfer Syntax UID and deprecates the
# is_little_endian / is_implicit_VR flags; pydicom 2.x still needs them.
PYDICOM_3 = int(pydicom.__version__.split(".")[0]) >= 3

# Bumped whenever the DICOM output changes in a way that makes cached conversions stale.
# Version 2: corrected patient geometry (LPS, standard axial layout) and one SEG object
# per mask source instead of one per class.
CONVERTER_VERSION = "2"
VERSION_MARKER = "converter_version.txt"

MANUFACTURER = "Hitbase-MRI research prototype"
MANUFACTURER_MODEL = "NIfTI to DICOM converter"

# NIfTI RAS+ to DICOM LPS+.
RAS_TO_LPS = np.diag([-1.0, -1.0, 1.0])

# BraTS 2024 GLI label values: 1=NETC, 2=SNFH, 3=ET, 4=RC
# (verified on ground truth: label 3 is hyperintense on t1c, i.e. enhancing tissue).
# Each entry: label value, short name, full name, CIELab display colour and the nearest
# SNOMED CT concept as (code, scheme, meaning). The BraTS classes have no exact SNOMED equivalents, so the coded
# property type is an approximation; the segment label carries the BraTS class name.
SEGMENT_CLASSES = [
    (1, "NETC", "Non-enhancing tumor core", (87.74, -86.18, 83.18),      # green
     ("6574001", "SCT", "Necrosis")),
    (2, "SNFH", "Surrounding non-enhancing FLAIR hyperintensity",
     (97.14, -21.55, 94.48),                                             # yellow
     ("79654002", "SCT", "Edema")),
    (3, "ET", "Enhancing tissue", (53.24, 80.09, 67.20),                 # red
     ("108369006", "SCT", "Neoplasm")),
    (4, "RC", "Resection cavity", (32.30, 79.19, -107.86),               # blue
     ("245849007", "SCT", "Post-surgical anatomy")),
]

# How each kind of mask is described in the DICOM SEG object. Ground truth and model
# output must never be confused in a viewer, so they differ in series number, series
# description, segment labels, algorithm type and algorithm name.
SEG_SOURCES = {
    "ground_truth": {
        "series_number": 1000,
        "series_description": "SEG ground truth (BraTS 2024 reference annotation)",
        "label_suffix": "ground truth",
        "content_label": "GROUND_TRUTH",
        # BraTS reference labels are automated pre-segmentations refined and approved
        # by neuroradiologists.
        "algorithm_type": hd.seg.SegmentAlgorithmTypeValues.SEMIAUTOMATIC,
        "algorithm_name": "BraTS 2024 reference annotation",
        "algorithm_family": ("123109", "DCM", "Manual Processing"),
    },
    "prediction": {
        "series_number": 2000,
        "series_description": "SEG model prediction (SwinUNETR, research use only)",
        "label_suffix": "prediction",
        "content_label": "PREDICTION",
        "algorithm_type": hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
        "algorithm_name": "SwinUNETR (Hitbase-MRI)",
        "algorithm_family": ("123110", "DCM", "Artificial Intelligence"),
    },
}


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


def generate_instance_uid(*parts: object) -> str:
    """
    Generate a deterministic SOP Instance (or tracking) UID from identifying parts.

    Re-converting the same scan yields the same UIDs, so a repeated upload is
    recognised by Orthanc as the same instances instead of creating duplicates.
    DICOM UIDs can only contain digits (0-9) and dots (.).

    Args:
        *parts: Values that identify the instance (e.g. kind, patient ID, series, slice).

    Returns:
        A UID string under the same root as the study and series UIDs.
    """
    key = "_".join(str(p) for p in parts)
    hash_obj = hashlib.sha256(f"instance_{key}".encode())
    hash_int = int.from_bytes(hash_obj.digest()[:8], byteorder='big')
    return f"1.2.826.0.1.3680043.8.498.{hash_int}"


# ==================== Geometry ====================

def axial_frames_and_geometry(nifti_img: nib.Nifti1Image) -> tuple[np.ndarray, dict]:
    """
    Reorient a NIfTI volume into DICOM axial frames and compute their LPS geometry.

    The volume is reordered to the closest RAS voxel order from its own affine (no
    resampling), then each axial slice is laid out with columns running Right to Left
    and rows running Anterior to Posterior. For an oblique affine the closest axes are
    used and the direction cosines keep the exact obliquity.

    Args:
        nifti_img: Any 3D NIfTI image.

    Returns:
        A tuple `(frames, geometry)`. `frames` has shape (slices, rows, columns), with
        `frames[k, r, c]` the voxel at the `k`-th slice from the inferior end, `r`-th
        row from the anterior edge and `c`-th column from the patient's right edge.
        `geometry` holds, in DICOM LPS millimetres:
            orientation: ImageOrientationPatient (6 floats: row vector, column vector)
            pixel_spacing: PixelSpacing [between rows, between columns]
            slice_spacing: distance between adjacent slice centres
            origin: ImagePositionPatient of slice 0 (centre of pixel row 0, column 0)
            slice_step: vector from one slice to the next
    """
    canonical = nib.as_closest_canonical(nifti_img)  # voxel axes: i to R, j to A, k to S
    data = np.asanyarray(canonical.dataobj)
    if data.ndim != 3:
        raise ValueError(f"Expected a 3D volume, got shape {data.shape}")
    affine = canonical.affine
    n_i, n_j, _ = data.shape

    # frames[k, r, c] = data[n_i - 1 - c, n_j - 1 - r, k]
    frames = data[::-1, ::-1, :].transpose(2, 1, 0)

    i_vec, j_vec, k_vec = affine[:3, 0], affine[:3, 1], affine[:3, 2]
    col_spacing = float(np.linalg.norm(i_vec))  # between adjacent columns
    row_spacing = float(np.linalg.norm(j_vec))  # between adjacent rows

    # Increasing column index walks toward smaller i, increasing row index toward smaller j.
    row_cosine = RAS_TO_LPS @ (-i_vec / col_spacing)
    col_cosine = RAS_TO_LPS @ (-j_vec / row_spacing)
    first_pixel_ras = affine @ np.array([n_i - 1, n_j - 1, 0, 1.0])

    geometry = {
        "orientation": row_cosine.tolist() + col_cosine.tolist(),
        "pixel_spacing": [row_spacing, col_spacing],
        "slice_spacing": float(np.linalg.norm(k_vec)),
        "origin": RAS_TO_LPS @ first_pixel_ras[:3],
        "slice_step": RAS_TO_LPS @ k_vec,
    }
    return np.ascontiguousarray(frames), geometry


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

    Returns:
        Paths of the written DICOM files, ordered inferior to superior.
    """
    frames, geometry = axial_frames_and_geometry(nib.load(nifti_path))
    data = frames.astype(np.float64)

    # --- DATA NORMALIZATION ---
    # BraTS intensities are arbitrary scanner units, so each series is rescaled to the
    # 12-bit range. Voxel values in the DICOM files are therefore display values only.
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
    num_slices, rows, columns = data_normalized.shape
    now = datetime.now()

    for slice_idx in range(num_slices):
        # Position of the first pixel of this slice: origin + slice index * slice vector
        position = geometry["origin"] + geometry["slice_step"] * slice_idx

        filename = f"series_{series_number}_{modality_name}_slice_{slice_idx:04d}.dcm"

        # Create DICOM dataset
        file_meta = pydicom.dataset.FileMetaDataset()
        file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.4"  # MR Image Storage
        file_meta.MediaStorageSOPInstanceUID = generate_instance_uid(
            "mr", patient_id, series_number, slice_idx
        )
        file_meta.TransferSyntaxUID = ImplicitVRLittleEndian
        file_meta.ImplementationClassUID = PYDICOM_IMPLEMENTATION_UID

        ds = FileDataset(
            filename,
            {},
            file_meta=file_meta,
            preamble=b"\0" * 128
        )

        if not PYDICOM_3:
            ds.is_little_endian = True
            ds.is_implicit_VR = True

        # Patient / Study / Series
        ds.PatientName = f"{patient_id}^"
        ds.PatientID = patient_id
        ds.PatientBirthDate = ""
        ds.PatientSex = ""
        ds.StudyInstanceUID = study_uid
        ds.StudyDate = now.strftime("%Y%m%d")
        ds.StudyTime = now.strftime("%H%M%S")
        ds.StudyID = patient_id[:16]
        ds.AccessionNumber = ""

        ds.SeriesInstanceUID = series_uid
        ds.SeriesNumber = series_number
        ds.SeriesDescription = series_description
        ds.Modality = "MR"
        ds.Manufacturer = MANUFACTURER
        ds.ManufacturerModelName = MANUFACTURER_MODEL

        # Geometry (LPS). Viewers use these tags for orientation markers, MPR and
        # for placing the segmentation, so they must describe the pixels exactly.
        ds.FrameOfReferenceUID = frame_of_reference_uid
        ds.InstanceNumber = slice_idx + 1

        # Use formatting to ensure precision consistency in string representation
        ds.ImagePositionPatient = [f"{x:.6f}" for x in position]
        ds.ImageOrientationPatient = [f"{x:.6f}" for x in geometry["orientation"]]
        ds.SliceThickness = f"{geometry['slice_spacing']:.6f}"
        ds.SpacingBetweenSlices = f"{geometry['slice_spacing']:.6f}"
        ds.PixelSpacing = [f"{x:.6f}" for x in geometry["pixel_spacing"]]

        # Pixel Data
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.Rows = rows
        ds.Columns = columns
        ds.BitsAllocated = 16
        ds.BitsStored = 12
        ds.HighBit = 11
        ds.PixelRepresentation = 0
        ds.PixelData = data_normalized[slice_idx].tobytes()

        # Save
        ds.SOPClassUID = file_meta.MediaStorageSOPClassUID
        ds.SOPInstanceUID = file_meta.MediaStorageSOPInstanceUID

        filepath = os.path.join(output_dir, filename)
        if PYDICOM_3:
            ds.save_as(filepath, enforce_file_format=True)
        else:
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
    output_path: str,
    source: str = "ground_truth",
) -> str | None:
    """
    Convert a segmentation NIfTI to one DICOM SEG object with a segment per class.

    The mask is reoriented with its own affine through the same function as the MR
    series, and must describe the same voxel grid as the reference series. The study
    and frame-of-reference UIDs are inherited from the reference images; the two UID
    arguments are kept for interface compatibility.

    Args:
        seg_nifti_path: Label map with BraTS 2024 values (0 background, 1-4 classes).
        patient_id: Patient identifier, used to derive deterministic UIDs.
        study_uid: Unused, see above.
        frame_of_reference_uid: Unused, see above.
        reference_dicom_dir: Directory holding the converted MR series.
        output_path: File to write.
        source: "ground_truth" or "prediction"; selects how the object is labelled.

    Returns:
        `output_path`, or None when the mask contains no labelled voxels.

    Raises:
        ValueError: If `source` is unknown, the reference series is missing, or the
            mask grid does not match the reference series.
    """
    if source not in SEG_SOURCES:
        raise ValueError(f"Unknown segmentation source: {source!r}")
    info = SEG_SOURCES[source]

    # 1. Load the mask in the same frame layout as the MR series
    frames, geometry = axial_frames_and_geometry(nib.load(seg_nifti_path))
    seg_data = np.rint(frames).astype(np.uint8)  # (slices, rows, columns)

    # 2. Load the reference series (series 1) ordered inferior to superior, i.e. in
    #    the order the frames are stacked
    reference_dicoms = []
    for f in os.listdir(reference_dicom_dir):
        if f.endswith('.dcm') and f.startswith('series_1_'):
            reference_dicoms.append(pydicom.dcmread(os.path.join(reference_dicom_dir, f)))

    if not reference_dicoms:
        raise ValueError(f"No reference DICOM files found in {reference_dicom_dir}")

    reference_dicoms.sort(key=lambda x: int(x.InstanceNumber))

    # 3. The mask must sit on exactly the voxel grid of the reference series
    first = reference_dicoms[0]
    expected_shape = (len(reference_dicoms), int(first.Rows), int(first.Columns))
    if seg_data.shape != expected_shape:
        raise ValueError(
            f"Mask grid {seg_data.shape} does not match the MR series {expected_shape}"
        )
    same_origin = np.allclose(
        geometry["origin"], [float(x) for x in first.ImagePositionPatient], atol=1e-2
    )
    same_orientation = np.allclose(
        geometry["orientation"], [float(x) for x in first.ImageOrientationPatient], atol=1e-4
    )
    if not (same_origin and same_orientation):
        raise ValueError("Mask affine does not match the MR series (origin or orientation)")

    # 4. One segment per class that is present. highdicom needs segment numbers to be
    #    contiguous from 1, so label values are remapped to 1..N in class order.
    segment_array = np.zeros_like(seg_data)
    descriptions = []
    for label_value, name, full_name, (l, a, b), property_type in SEGMENT_CLASSES:
        mask = seg_data == label_value
        if not np.any(mask):
            print(f"  [INFO] Skipping empty segment: {name}")
            continue

        segment_number = len(descriptions) + 1
        segment_array[mask] = segment_number
        desc = SegmentDescription(
            segment_number=segment_number,
            segment_label=f"{name} ({info['label_suffix']})",
            segmented_property_category=CodedConcept("85756007", "SCT", "Tissue"),
            segmented_property_type=CodedConcept(*property_type),
            algorithm_type=info["algorithm_type"],
            algorithm_identification=hd.AlgorithmIdentificationSequence(
                name=info["algorithm_name"],
                version="1.0",
                family=CodedConcept(*info["algorithm_family"]),
            ),
            tracking_uid=generate_instance_uid("seg-track", source, patient_id, label_value),
            tracking_id=f"{name}_{info['content_label']}",
        )
        desc.SegmentDescription = full_name
        desc.RecommendedDisplayCIELabValue = list(hd.color.CIELabColor(l, a, b).value)
        descriptions.append(desc)

    if not descriptions:
        print("Warning: No non-empty segments found.")
        return None

    # 5. Create the SEG object. Frame k of the mask belongs to reference image k.
    seg_dataset = Segmentation(
        source_images=reference_dicoms,
        pixel_array=segment_array,
        segmentation_type=hd.seg.SegmentationTypeValues.BINARY,
        segment_descriptions=descriptions,
        series_instance_uid=generate_series_uid(patient_id, info["series_number"]),
        series_number=info["series_number"],
        sop_instance_uid=generate_instance_uid("seg", source, patient_id),
        instance_number=1,
        manufacturer=MANUFACTURER,
        manufacturer_model_name=MANUFACTURER_MODEL,
        software_versions=CONVERTER_VERSION,
        device_serial_number="001",
        content_label=info["content_label"],
        content_description=info["series_description"],
        series_description=info["series_description"],
    )

    seg_dataset.save_as(output_path)
    return output_path


# ==================== Main Converter ====================

def seg_output_path(patient_output_dir: str, source: str) -> str:
    """Return the DICOM SEG file path for a mask source inside a converted case folder."""
    return os.path.join(patient_output_dir, f"segmentation_{source}.dcm")


def is_conversion_current(patient_output_dir: str) -> bool:
    """Tell whether a cached conversion was written by this converter version."""
    marker = os.path.join(patient_output_dir, VERSION_MARKER)
    if not os.path.isfile(marker):
        return False
    with open(marker, encoding="utf-8") as handle:
        return handle.read().strip() == CONVERTER_VERSION


def convert_patient_to_dicom(
    patient_id: str,
    data_dirs: list[str],
    output_cache_dir: str,
    prediction_path: str | None = None,
) -> dict:
    """
    Main orchestrator: Convert all NIfTI files for a patient to DICOM.

    Searches for patient folder across multiple data directories,
    converts 4 MR modalities, the ground-truth mask if the case has one and,
    optionally, a model prediction, each mask as its own DICOM SEG series.

    Args:
        patient_id: Patient identifier (e.g., "BraTS-GLI-00005-100")
        data_dirs: List of directories to search for patient data
        output_cache_dir: Directory to cache converted DICOM files
        prediction_path: Optional predicted mask (.nii.gz) on the same voxel grid

    Returns:
        Dictionary with conversion results:
        {
            "patient_id": str,
            "study_uid": str,
            "dicom_dir": str,
            "series_count": int,
            "has_segmentation": bool,   # ground truth converted
            "has_prediction": bool      # model prediction converted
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

    # Masks to convert: ground truth if the case has one, prediction if given
    masks = {}
    seg_path = os.path.join(patient_dir, f"{patient_id}-seg.nii.gz")
    if os.path.exists(seg_path):
        masks["ground_truth"] = seg_path
    if prediction_path is not None:
        if not os.path.isfile(prediction_path):
            raise FileNotFoundError(f"Prediction mask not found: {prediction_path}")
        masks["prediction"] = prediction_path

    # Create output directory, dropping files from an earlier conversion of this case
    patient_output_dir = os.path.join(output_cache_dir, patient_id)
    os.makedirs(patient_output_dir, exist_ok=True)
    for name in os.listdir(patient_output_dir):
        if name.endswith(".dcm") or name == VERSION_MARKER:
            os.remove(os.path.join(patient_output_dir, name))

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

    # Convert the masks. A mask that cannot be converted is reported and skipped; the
    # MR series are still usable.
    converted = {}
    for source, mask_path in masks.items():
        print(f"  Converting segmentation ({source})...")
        try:
            written = create_dicom_seg(
                seg_nifti_path=mask_path,
                patient_id=patient_id,
                study_uid=study_uid,
                frame_of_reference_uid=frame_of_reference_uid,
                reference_dicom_dir=patient_output_dir,
                output_path=seg_output_path(patient_output_dir, source),
                source=source,
            )
            converted[source] = written is not None
        except Exception as e:
            print(f"  WARNING: Segmentation conversion failed ({source}): {e}")
            print(f"  Continuing without it...")
            converted[source] = False

    with open(os.path.join(patient_output_dir, VERSION_MARKER), "w", encoding="utf-8") as handle:
        handle.write(CONVERTER_VERSION + "\n")

    print(f"Conversion complete for {patient_id}")

    has_seg = converted.get("ground_truth", False)
    has_prediction = converted.get("prediction", False)
    return {
        "patient_id": patient_id,
        "study_uid": study_uid,
        "dicom_dir": patient_output_dir,
        "series_count": len(modalities) + int(has_seg) + int(has_prediction),
        "has_segmentation": has_seg,
        "has_prediction": has_prediction,
    }
