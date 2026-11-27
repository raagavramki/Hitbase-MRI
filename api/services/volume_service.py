"""
Volume service for loading and processing NIfTI volume files.

Handles:
- NIfTI file loading with nibabel
- Geometry extraction (shape, spacing, origin) from affine matrix
- Memory-efficient slice reading using nibabel's array proxy
- Min/max intensity computation for Window/Level defaults
- Reorienting slices for display from each volume's own affine

Notes:
- Orientation: NIfTI files can be stored in any axis order and direction (BraTS 2024
  is LAS). Slices are never served in storage order: read_slice() reorients them into
  the display convention documented at DISPLAY_AXCODES below.
- Memory: Uses nibabel's lazy array proxy to avoid loading entire volumes into memory
  for single slice reads.
- Window/Level: Always computes actual min/max from data.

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


# ==================== Display Convention ====================

# Slices are served in the radiological display convention. Row 0 of a slice is the top
# of the screen and column 0 is the left of the screen:
#
#   axial:    top = Anterior, bottom = Posterior, left = patient Right, right = patient Left
#   coronal:  top = Superior, bottom = Inferior,  left = patient Right, right = patient Left
#   sagittal: top = Superior, bottom = Inferior,  left = Anterior,      right = Posterior
#
# Slice index 0 is the most Inferior (axial), most Posterior (coronal) or most Right
# (sagittal) slice; the index increases toward Superior, Anterior and Left.
#
# The table below is the single definition of that convention. For each slice axis
# (0 = sagittal, 1 = coronal, 2 = axial) it gives the anatomical direction in which the
# row index, the column index and the slice index increase, as nibabel axis codes.
DISPLAY_AXCODES: dict[int, tuple[str, str, str]] = {
    0: ("I", "P", "L"),  # sagittal
    1: ("I", "L", "A"),  # coronal
    2: ("P", "L", "S"),  # axial
}

# Axis order of the volume as the viewer navigates it: number of sagittal, coronal and
# axial slices, each counted in the direction its slice index increases.
DISPLAY_VOLUME_AXCODES: tuple[str, str, str] = tuple(
    DISPLAY_AXCODES[axis][2] for axis in (0, 1, 2)
)

_OPPOSITE_AXCODE = {"L": "R", "R": "L", "A": "P", "P": "A", "S": "I", "I": "S"}


def slice_edge_labels(axis: int) -> tuple[str, str, str, str]:
    """
    Get the anatomical letters at the four edges of a displayed slice.

    Args:
        axis: Slice axis (0 = sagittal, 1 = coronal, 2 = axial).

    Returns:
        Letters for the (left, right, top, bottom) screen edges, for example
        ("R", "L", "A", "P") for an axial slice.
    """
    row_code, col_code, _ = DISPLAY_AXCODES[axis]
    return (_OPPOSITE_AXCODE[col_code], col_code, _OPPOSITE_AXCODE[row_code], row_code)


def _orientation_transform(affine: np.ndarray, axcodes: tuple[str, str, str]) -> np.ndarray:
    """
    Map the stored array axes of a volume onto a target anatomical orientation.

    The stored orientation comes from nibabel's io_orientation, which assigns each array
    axis to the closest anatomical axis. For an oblique affine the result is therefore
    the nearest cardinal orientation; the data are never resampled.

    Args:
        affine: 4x4 voxel-to-world (RAS+) affine of the volume.
        axcodes: Direction in which each target axis increases (nibabel axis codes).

    Returns:
        Integer array of shape (3, 2). Row i holds, for stored array axis i, the target
        axis it becomes and 1 or -1 depending on whether it must be flipped.

    Raises:
        ValueError: If the affine does not define an orientation for every axis.
    """
    stored = nib.orientations.io_orientation(affine)
    if np.isnan(stored).any():
        raise ValueError("Cannot determine the volume orientation from its affine")
    target = nib.orientations.axcodes2ornt(axcodes)
    return nib.orientations.ornt_transform(stored, target).astype(int)


def resolve_volume_path(file_path: str) -> Path:
    """
    Resolve a stored volume path on the current machine.

    The viewer database stores absolute paths. Records created on another machine or
    in another checkout (including paths that use backslash separators) do not exist
    here, so the part from the `data` folder onwards is re-anchored at this project's
    root.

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

    Geometry is taken from the NIfTI affine matrix, because an image and its
    segmentation overlay only line up if both are placed by their affines.

    Attributes:
        shape: Volume dimensions (x, y, z) in voxels.
        spacing: Voxel spacing (x, y, z) in mm, derived from affine.
        origin: Volume origin (x, y, z) in mm, from affine translation.
        direction_cosines: 9-element list: the unit direction of array axis x, then y,
            then z, each in RAS+ world coordinates.
        affine: 4x4 voxel-to-world affine the other fields were derived from.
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

    MR intensities have no fixed scale, so Window/Level defaults are always derived
    from the actual min/max of the data.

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

    The service uses nibabel's lazy array proxy so that reading one slice does
    not hold a whole volume in memory.
    """

    # Slice axes are anatomical planes, whatever the storage order of the file
    AXIS_NAMES = {
        0: "sagittal",   # slices stacked along the left-right axis
        1: "coronal",    # slices stacked along the posterior-anterior axis
        2: "axial",      # slices stacked along the inferior-superior axis
    }

    def __init__(self) -> None:
        """Initialize the volume service."""
        pass

    # ==================== Geometry Extraction ====================

    def _extract_geometry(
        self,
        affine: np.ndarray,
        shape: tuple[int, ...],
    ) -> VolumeGeometry:
        """
        Extract geometry information from a voxel-to-world affine.

        Same derivation as api/dicom_converter.py:
        - Spacing from affine column magnitudes
        - Origin from affine translation column
        - Direction cosines from normalized affine columns

        Args:
            affine: 4x4 voxel-to-world (RAS+) affine.
            shape: Array shape the affine applies to; only the first 3 dims are used.

        Returns:
            VolumeGeometry with extracted spatial information.
        """
        # Extract spacing from affine column magnitudes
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

        # Unit direction of each array axis in turn (x, then y, then z)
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

        To limit memory use on large volumes, we sample a subset of slices
        to estimate min/max rather than loading the entire volume. For
        accurate stats on small volumes or when precision is critical, set
        sample_slices=0 to load full volume.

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
            # Sample evenly spaced slices (along the stored third axis; min/max do not
            # depend on orientation) to avoid loading the full volume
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

        # Extract geometry (first 3 dims; a 4th dim, if present, is ignored)
        geometry = self._extract_geometry(nifti_img.affine, nifti_img.shape[:3])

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
        Read a single 2D slice from a NIfTI volume, oriented for display.

        The slice is taken along the anatomical axis that was asked for, whatever the
        storage order of the file, and is returned in the display convention defined
        by DISPLAY_AXCODES: row 0 is the top of the screen, column 0 the left. The
        orientation comes from the volume's own affine, so an image and a mask stored
        in different orientations still line up. For an oblique affine the closest
        cardinal orientation is used; the data are not resampled.

        Uses nibabel's array proxy to load only the requested slice without
        holding the entire volume in memory.

        Args:
            file_path: Path to the NIfTI file.
            slice_index: Index of the slice to read (0-based). Index 0 is the most
                Inferior (axial), Posterior (coronal) or Right (sagittal) slice.
            axis: Anatomical axis perpendicular to the slice plane:
                  0 = sagittal
                  1 = coronal
                  2 = axial [default]

        Returns:
            2D float32 numpy array (rows, columns) containing the slice data.

        Raises:
            FileNotFoundError: If the file doesn't exist.
            ValueError: If slice_index or axis is out of bounds, or the affine does
                not define an orientation.
        """
        path = resolve_volume_path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"Volume file not found: {file_path}")

        if axis not in (0, 1, 2):
            raise ValueError(f"Invalid axis: {axis}. Must be 0, 1, or 2.")

        # Load lazily (header only until the data are indexed)
        nifti_img = nib.load(str(path))
        shape = nifti_img.shape[:3]

        # Which stored array axis becomes the display row, column and slice axis, and
        # whether each one runs against the display direction
        transform = _orientation_transform(nifti_img.affine, DISPLAY_AXCODES[axis])
        row_axis, col_axis, slice_axis = (int(a) for a in np.argsort(transform[:, 0]))
        row_flip, col_flip, slice_flip = (
            transform[a, 1] < 0 for a in (row_axis, col_axis, slice_axis)
        )

        # Validate slice index
        max_index = shape[slice_axis] - 1
        if slice_index < 0 or slice_index > max_index:
            raise ValueError(
                f"Slice index {slice_index} out of bounds for axis {axis} "
                f"(valid range: 0-{max_index})"
            )

        # Extract slice using nibabel's array proxy
        # This avoids loading the full volume into memory
        indexer: list[slice | int] = [slice(None)] * 3
        indexer[slice_axis] = max_index - slice_index if slice_flip else slice_index
        # A 4D file is shown at its first timepoint, as in load_volume_data()
        indexer.extend([0] * (len(nifti_img.shape) - 3))
        slice_data = np.asarray(nifti_img.dataobj[tuple(indexer)])

        # The two remaining axes are still in storage order: put rows first, then
        # make both run in the display direction
        if row_axis > col_axis:
            slice_data = slice_data.T
        if row_flip:
            slice_data = slice_data[::-1, :]
        if col_flip:
            slice_data = slice_data[:, ::-1]

        return np.ascontiguousarray(slice_data, dtype=np.float32)

    def read_slice_with_metadata(
        self,
        file_path: str,
        slice_index: int,
        axis: int = 2,
    ) -> tuple[np.ndarray, dict]:
        """
        Read a slice with additional metadata for rendering.

        Returns the display-oriented slice (see read_slice) along with the
        position and orientation information needed to show it.

        Args:
            file_path: Path to the NIfTI file.
            slice_index: Index of the slice to read.
            axis: Anatomical axis perpendicular to the slice plane (0, 1, or 2).

        Returns:
            Tuple of (slice_array, metadata_dict) where metadata contains:
            - shape: (rows, columns) of the slice, i.e. (height, width)
            - axis: which axis was sliced
            - axis_name: human-readable axis name
            - slice_index: the index that was read
            - total_slices: total slices along this axis
            - orientation: anatomical letters at the (left, right, top, bottom) edges
        """
        slice_data = self.read_slice(file_path, slice_index, axis)

        metadata = {
            "shape": slice_data.shape,
            "axis": axis,
            "axis_name": self.AXIS_NAMES.get(axis, "unknown"),
            "slice_index": slice_index,
            "total_slices": self.get_display_geometry(file_path).shape[axis],
            "orientation": slice_edge_labels(axis),
        }

        return slice_data, metadata

    def get_display_geometry(self, file_path: str) -> VolumeGeometry:
        """
        Get the geometry of a volume as the viewer navigates it, without loading data.

        The axes are reordered and flipped to DISPLAY_VOLUME_AXCODES, so shape[axis]
        is the number of slices read_slice() serves for that axis and spacing[axis]
        the distance between them. Only the header is read.

        Args:
            file_path: Path to the NIfTI file.

        Returns:
            VolumeGeometry in display axis order (sagittal, coronal, axial).

        Raises:
            FileNotFoundError: If the file doesn't exist.
            ValueError: If the affine does not define an orientation.
        """
        path = resolve_volume_path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"Volume file not found: {file_path}")

        nifti_img = nib.load(str(path))
        shape = nifti_img.shape[:3]

        transform = _orientation_transform(nifti_img.affine, DISPLAY_VOLUME_AXCODES)
        display_shape = tuple(int(shape[a]) for a in np.argsort(transform[:, 0]))
        # Affine of the reoriented voxel grid: display voxel -> stored voxel -> world
        display_affine = nifti_img.affine @ nib.orientations.inv_ornt_aff(transform, shape)

        return self._extract_geometry(display_affine, display_shape)

    # ==================== Full Volume Loading ====================

    def load_volume_data(self, file_path: str) -> np.ndarray:
        """
        Load the entire volume data into memory.

        The array is returned in file storage order. It is NOT reoriented to the
        display convention that read_slice() uses.

        WARNING: This can consume significant memory for large volumes.
        Use read_slice() for slice-by-slice access when possible.

        Args:
            file_path: Path to the NIfTI file.

        Returns:
            3D numpy array with volume data as float32, in storage axis order.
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
            Tuple of (x, y, z) dimensions in file storage order. See
            get_display_geometry() for the shape in display order.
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

        The overlay is drawn voxel-for-voxel on the image, so both files must
        share the same grid. Geometry is compared in storage order: files stored
        in different orientations are reported as mismatched even if they cover
        the same anatomy.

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
