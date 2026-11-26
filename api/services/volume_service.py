"""
Volume service for loading and processing NIfTI volume files.

Handles:
- NIfTI file loading with nibabel
- Geometry extraction (shape, spacing, origin) from affine matrix
- Memory-efficient slice reading using nibabel's array proxy
- Min/max intensity computation for Window/Level defaults

Per PITFALLS.md:
- Pitfall 1 (RAS/LPS): We work in NIfTI's native RAS+ coordinate system.
  Coordinate transformation to viewer space happens at the frontend.
- Pitfall 3 (Memory): Uses nibabel's memory-mapped loading to avoid loading
  entire volumes into memory for single slice reads.
- Pitfall 4 (Window/Level): Always computes actual min/max from data.

Usage:
    from services.volume_service import VolumeService

    service = VolumeService()
    volume_data = service.process_volume_file("/path/to/volume.nii.gz")
    slice_array = service.read_slice("/path/to/volume.nii.gz", slice_index=77, axis=2)
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Literal
import warnings

import numpy as np
import nibabel as nib

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def resolve_volume_path(file_path: str) -> Path:
    """
    Resolve a stored volume path on the current machine.

    The viewer database stores absolute paths. Records created on another machine (for
    example Windows paths such as C:\\Users\\...\\Hitbase-MRI\\data\\uploads\\...) do not
    exist here, so the part from the `data` folder onwards is re-anchored at this
    project's root.

    Args:
        file_path: Path as stored in the database.

    Returns:
        A path that exists on this machine, or the original path if no match is found.
    """
    path = Path(file_path)
    if path.exists():
        return path
    parts = file_path.replace("\\", "/").split("/")
    if "data" in parts:
        candidate = PROJECT_ROOT.joinpath(*parts[parts.index("data"):])
        if candidate.exists():
            return candidate
    return path


# ==================== Data Classes ====================

@dataclass
class VolumeGeometry:
    """
    Geometry information extracted from a NIfTI volume.

    Per PITFALLS.md Pitfall 2: Geometry must be extracted correctly
    from the NIfTI affine matrix for proper overlay alignment.

    Attributes:
        shape: Volume dimensions (x, y, z) in voxels.
        spacing: Voxel spacing (x, y, z) in mm, derived from affine.
        origin: Volume origin (x, y, z) in mm, from affine translation.
        direction_cosines: 9-element list of direction cosines (row-major 3x3).
        affine: Original 4x4 affine transformation matrix.
    """

    shape: tuple[int, int, int]
    spacing: tuple[float, float, float]
    origin: tuple[float, float, float]
    direction_cosines: list[float]
    affine: np.ndarray


@dataclass
class VolumeIntensityStats:
    """
    Intensity statistics for a volume.

    Per PITFALLS.md Pitfall 4: Always calculate actual min/max
    for proper Window/Level defaults.

    Attributes:
        min_value: Minimum voxel intensity.
        max_value: Maximum voxel intensity.
        data_type: NumPy dtype string (e.g., "float32", "uint16").
    """

    min_value: float
    max_value: float
    data_type: str


@dataclass
class VolumeMetadata:
    """
    Complete metadata for a processed volume file.

    Contains all information needed to create a VolumeCreate schema.

    Attributes:
        file_path: Absolute path to the volume file.
        file_format: Format string ("nifti" or "dicom").
        geometry: VolumeGeometry with spatial information.
        intensity: VolumeIntensityStats with value range.
    """

    file_path: str
    file_format: str
    geometry: VolumeGeometry
    intensity: VolumeIntensityStats


# ==================== Volume Service ====================

class VolumeService:
    """
    Service for loading and processing NIfTI volume files.

    Provides memory-efficient methods for:
    - Extracting volume metadata from NIfTI files
    - Reading individual slices without loading full volume
    - Computing intensity statistics

    The service uses nibabel's memory-mapped loading to minimize
    memory usage, addressing PITFALLS.md Pitfall 3 (Memory Exhaustion).
    """

    # Supported axis names for slice extraction
    AXIS_NAMES = {
        0: "sagittal",   # X-axis (left-right)
        1: "coronal",    # Y-axis (front-back)
        2: "axial",      # Z-axis (head-feet)
    }

    def __init__(self) -> None:
        """Initialize the volume service."""
        pass

    # ==================== Geometry Extraction ====================

    def _extract_geometry(self, nifti_img: nib.Nifti1Image) -> VolumeGeometry:
        """
        Extract geometry information from a NIfTI image.

        Per api/dicom_converter.py pattern, extracts:
        - Spacing from affine column magnitudes
        - Origin from affine translation column
        - Direction cosines from normalized affine columns

        Args:
            nifti_img: Loaded nibabel NIfTI image.

        Returns:
            VolumeGeometry with extracted spatial information.
        """
        affine = nifti_img.affine
        header = nifti_img.header
        shape = nifti_img.shape[:3]  # First 3 dims (ignore 4th if present)

        # Extract spacing from affine column magnitudes
        # Consistent with api/dicom_converter.py lines 130-145
        x_vec = affine[:3, 0]
        y_vec = affine[:3, 1]
        z_vec = affine[:3, 2]

        spacing_x = float(np.linalg.norm(x_vec))
        spacing_y = float(np.linalg.norm(y_vec))
        spacing_z = float(np.linalg.norm(z_vec))

        # Extract origin from affine translation (column 3)
        origin = affine[:3, 3]

        # Extract direction cosines (normalized vectors)
        # These form a 3x3 rotation matrix
        if spacing_x > 0:
            x_cosine = x_vec / spacing_x
        else:
            x_cosine = np.array([1, 0, 0])

        if spacing_y > 0:
            y_cosine = y_vec / spacing_y
        else:
            y_cosine = np.array([0, 1, 0])

        if spacing_z > 0:
            z_cosine = z_vec / spacing_z
        else:
            z_cosine = np.array([0, 0, 1])

        # Direction cosines as row-major 3x3 matrix flattened
        direction_cosines = (
            x_cosine.tolist() + y_cosine.tolist() + z_cosine.tolist()
        )

        return VolumeGeometry(
            shape=(int(shape[0]), int(shape[1]), int(shape[2])),
            spacing=(spacing_x, spacing_y, spacing_z),
            origin=(float(origin[0]), float(origin[1]), float(origin[2])),
            direction_cosines=direction_cosines,
            affine=affine.copy(),
        )

    # ==================== Intensity Statistics ====================

    def _compute_intensity_stats(
        self,
        nifti_img: nib.Nifti1Image,
        sample_slices: int = 10,
    ) -> VolumeIntensityStats:
        """
        Compute intensity statistics from a NIfTI image.

        Per PITFALLS.md Pitfall 3 (Memory): For large volumes, we sample
        a subset of slices to estimate min/max rather than loading the
        entire volume. For accurate stats on small volumes or when
        precision is critical, set sample_slices=0 to load full volume.

        Args:
            nifti_img: Loaded nibabel NIfTI image.
            sample_slices: Number of slices to sample for stats estimation.
                          If 0 or >= num_slices, loads entire volume.

        Returns:
            VolumeIntensityStats with min, max, and dtype.
        """
        data_obj = nifti_img.dataobj
        shape = nifti_img.shape[:3]
        num_slices = shape[2]

        # Determine data type
        dtype = nifti_img.get_data_dtype()
        dtype_str = str(dtype)

        # Map common dtypes to cleaner names
        dtype_mapping = {
            "float64": "float64",
            "float32": "float32",
            "int16": "int16",
            "int32": "int32",
            "uint8": "uint8",
            "uint16": "uint16",
        }
        data_type = dtype_mapping.get(dtype_str, dtype_str)

        # Decide whether to sample or load full volume
        if sample_slices <= 0 or sample_slices >= num_slices:
            # Load entire volume
            data = np.asarray(data_obj)
            min_val = float(np.nanmin(data))
            max_val = float(np.nanmax(data))
        else:
            # Sample evenly spaced slices for memory efficiency
            # Per PITFALLS.md Pitfall 3: avoid loading full volume
            slice_indices = np.linspace(0, num_slices - 1, sample_slices, dtype=int)

            min_vals = []
            max_vals = []

            for idx in slice_indices:
                # Use array proxy to load only one slice
                # nibabel supports slicing without loading full volume
                slice_data = np.asarray(data_obj[:, :, idx])
                min_vals.append(float(np.nanmin(slice_data)))
                max_vals.append(float(np.nanmax(slice_data)))

            min_val = min(min_vals)
            max_val = max(max_vals)

        return VolumeIntensityStats(
            min_value=min_val,
            max_value=max_val,
            data_type=data_type,
        )

    # ==================== Main Processing Method ====================

    def process_volume_file(
        self,
        file_path: str,
        compute_full_stats: bool = False,
    ) -> VolumeMetadata:
        """
        Process a NIfTI volume file and extract all metadata.

        Reads the file, extracts geometry from the affine matrix,
        and computes intensity statistics for Window/Level defaults.

        Args:
            file_path: Path to the NIfTI file (.nii or .nii.gz).
            compute_full_stats: If True, loads entire volume for exact
                               min/max. If False, samples slices for
                               memory efficiency.

        Returns:
            VolumeMetadata containing all extracted information.

        Raises:
            FileNotFoundError: If the file doesn't exist.
            ValueError: If the file is not a valid NIfTI file.
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"Volume file not found: {file_path}")

        # Validate file extension
        valid_extensions = {".nii", ".nii.gz", ".gz"}
        if not any(str(path).endswith(ext) for ext in [".nii", ".nii.gz"]):
            raise ValueError(
                f"Unsupported file format: {path.suffix}. Expected .nii or .nii.gz"
            )

        try:
            # Load NIfTI image (lazy loading via mmap)
            nifti_img = nib.load(str(path))
        except Exception as e:
            raise ValueError(f"Failed to load NIfTI file: {e}")

        # Validate dimensions
        if len(nifti_img.shape) < 3:
            raise ValueError(
                f"Invalid volume dimensions: {nifti_img.shape}. Expected 3D or 4D."
            )

        # Extract geometry
        geometry = self._extract_geometry(nifti_img)

        # Compute intensity statistics
        sample_count = 0 if compute_full_stats else 10
        intensity = self._compute_intensity_stats(nifti_img, sample_slices=sample_count)

        return VolumeMetadata(
            file_path=str(path.absolute()),
            file_format="nifti",
            geometry=geometry,
            intensity=intensity,
        )

    # ==================== Slice Reading ====================

    def read_slice(
        self,
        file_path: str,
        slice_index: int,
        axis: int = 2,
    ) -> np.ndarray:
        """
        Read a single 2D slice from a NIfTI volume.

        Per PITFALLS.md Pitfall 3 (Memory): Uses nibabel's array proxy
        to load only the requested slice without loading the entire
        volume into memory.

        Args:
            file_path: Path to the NIfTI file.
            slice_index: Index of the slice to read (0-based).
            axis: Axis perpendicular to the slice plane:
                  0 = sagittal (YZ plane, slice along X)
                  1 = coronal (XZ plane, slice along Y)
                  2 = axial (XY plane, slice along Z) [default]

        Returns:
            2D numpy array containing the slice data.

        Raises:
            FileNotFoundError: If the file doesn't exist.
            ValueError: If slice_index or axis is out of bounds.
        """
        path = resolve_volume_path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"Volume file not found: {file_path}")

        if axis not in (0, 1, 2):
            raise ValueError(f"Invalid axis: {axis}. Must be 0, 1, or 2.")

        # Load with memory mapping
        nifti_img = nib.load(str(path))
        shape = nifti_img.shape[:3]

        # Validate slice index
        max_index = shape[axis] - 1
        if slice_index < 0 or slice_index > max_index:
            raise ValueError(
                f"Slice index {slice_index} out of bounds for axis {axis} "
                f"(valid range: 0-{max_index})"
            )

        # Extract slice using nibabel's array proxy
        # This avoids loading the full volume into memory
        data_obj = nifti_img.dataobj

        if axis == 0:
            # Sagittal: slice along X axis -> returns YZ plane
            slice_data = np.asarray(data_obj[slice_index, :, :])
        elif axis == 1:
            # Coronal: slice along Y axis -> returns XZ plane
            slice_data = np.asarray(data_obj[:, slice_index, :])
        else:  # axis == 2
            # Axial: slice along Z axis -> returns XY plane
            slice_data = np.asarray(data_obj[:, :, slice_index])

        return slice_data.astype(np.float32)

    def read_slice_with_metadata(
        self,
        file_path: str,
        slice_index: int,
        axis: int = 2,
    ) -> tuple[np.ndarray, dict]:
        """
        Read a slice with additional metadata for rendering.

        Returns the slice data along with position and orientation
        information needed for proper display.

        Args:
            file_path: Path to the NIfTI file.
            slice_index: Index of the slice to read.
            axis: Axis perpendicular to the slice plane (0, 1, or 2).

        Returns:
            Tuple of (slice_array, metadata_dict) where metadata contains:
            - shape: (height, width) of the slice
            - axis: which axis was sliced
            - axis_name: human-readable axis name
            - slice_index: the index that was read
            - total_slices: total slices along this axis
        """
        slice_data = self.read_slice(file_path, slice_index, axis)

        # Get volume info for metadata
        nifti_img = nib.load(str(resolve_volume_path(file_path)))
        shape = nifti_img.shape[:3]

        metadata = {
            "shape": slice_data.shape,
            "axis": axis,
            "axis_name": self.AXIS_NAMES.get(axis, "unknown"),
            "slice_index": slice_index,
            "total_slices": shape[axis],
        }

        return slice_data, metadata

    # ==================== Full Volume Loading ====================

    def load_volume_data(self, file_path: str) -> np.ndarray:
        """
        Load the entire volume data into memory.

        WARNING: Per PITFALLS.md Pitfall 3, this can consume significant
        memory for large volumes. Use read_slice() for slice-by-slice
        access when possible.

        Args:
            file_path: Path to the NIfTI file.

        Returns:
            3D numpy array with volume data as float32.
        """
        path = resolve_volume_path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"Volume file not found: {file_path}")

        nifti_img = nib.load(str(path))
        data = nifti_img.get_fdata(dtype=np.float32)

        # Ensure 3D (handle 4D volumes by taking first timepoint)
        if len(data.shape) > 3:
            warnings.warn(
                f"Volume has {len(data.shape)} dimensions, using first timepoint"
            )
            data = data[:, :, :, 0]

        return data

    # ==================== Utility Methods ====================

    def get_volume_shape(self, file_path: str) -> tuple[int, int, int]:
        """
        Get volume dimensions without loading data.

        Args:
            file_path: Path to the NIfTI file.

        Returns:
            Tuple of (x, y, z) dimensions.
        """
        nifti_img = nib.load(str(resolve_volume_path(file_path)))
        shape = nifti_img.shape[:3]
        return (int(shape[0]), int(shape[1]), int(shape[2]))

    def validate_volume_alignment(
        self,
        image_path: str,
        segmentation_path: str,
    ) -> tuple[bool, Optional[str]]:
        """
        Validate that an image and segmentation volume are aligned.

        Per PITFALLS.md Pitfall 5: Segmentation overlay must be
        pixel-aligned with the underlying image.

        Args:
            image_path: Path to the image NIfTI file.
            segmentation_path: Path to the segmentation NIfTI file.

        Returns:
            Tuple of (is_valid, error_message).
            If valid, error_message is None.
        """
        img_metadata = self.process_volume_file(image_path)
        seg_metadata = self.process_volume_file(segmentation_path)

        # Check shape match
        if img_metadata.geometry.shape != seg_metadata.geometry.shape:
            return False, (
                f"Shape mismatch: image {img_metadata.geometry.shape} "
                f"vs segmentation {seg_metadata.geometry.shape}"
            )

        # Check spacing match (with tolerance)
        spacing_tolerance = 0.001  # 1 micron
        img_spacing = img_metadata.geometry.spacing
        seg_spacing = seg_metadata.geometry.spacing

        for i, (img_s, seg_s) in enumerate(zip(img_spacing, seg_spacing)):
            if abs(img_s - seg_s) > spacing_tolerance:
                return False, (
                    f"Spacing mismatch on axis {i}: "
                    f"image {img_s:.4f} vs segmentation {seg_s:.4f}"
                )

        # Check origin match (with tolerance)
        origin_tolerance = 0.01  # 10 microns
        img_origin = img_metadata.geometry.origin
        seg_origin = seg_metadata.geometry.origin

        for i, (img_o, seg_o) in enumerate(zip(img_origin, seg_origin)):
            if abs(img_o - seg_o) > origin_tolerance:
                return False, (
                    f"Origin mismatch on axis {i}: "
                    f"image {img_o:.4f} vs segmentation {seg_o:.4f}"
                )

        return True, None


# ==================== Helper Functions ====================

def metadata_to_volume_create_dict(
    metadata: VolumeMetadata,
    series_id: str,
    is_segmentation: bool = False,
    segmentation_id: Optional[str] = None,
) -> dict:
    """
    Convert VolumeMetadata to a dictionary matching VolumeCreate schema.

    Convenience function for creating volumes in the database.

    Args:
        metadata: Processed volume metadata.
        series_id: Parent series ID for the volume.
        is_segmentation: Whether this volume is a segmentation mask.
        segmentation_id: ID of linked segmentation (for image volumes).

    Returns:
        Dictionary with keys matching VolumeCreate schema fields.
    """
    return {
        "series_id": series_id,
        "file_path": metadata.file_path,
        "file_format": metadata.file_format,
        "shape_x": metadata.geometry.shape[0],
        "shape_y": metadata.geometry.shape[1],
        "shape_z": metadata.geometry.shape[2],
        "spacing_x": metadata.geometry.spacing[0],
        "spacing_y": metadata.geometry.spacing[1],
        "spacing_z": metadata.geometry.spacing[2],
        "origin_x": metadata.geometry.origin[0],
        "origin_y": metadata.geometry.origin[1],
        "origin_z": metadata.geometry.origin[2],
        "data_type": metadata.intensity.data_type,
        "min_value": metadata.intensity.min_value,
        "max_value": metadata.intensity.max_value,
        "is_segmentation": is_segmentation,
        "segmentation_id": segmentation_id,
    }
