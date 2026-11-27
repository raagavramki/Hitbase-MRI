"""
Pydantic schemas for the MRI Viewer API.

Provides strictly-typed request/response models.
These schemas are used for:
- API request validation
- API response serialization
- OpenAPI documentation generation

Naming conventions:
- {Entity}Create: Input schema for creating new records
- {Entity}Response: Output schema for single record responses
- {Entity}ListResponse: Output schema for paginated list responses
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


# ==================== Patient Schemas ====================

class PatientBase(BaseModel):
    """Base schema with common patient fields."""

    patient_id: str = Field(..., description="Unique patient identifier (e.g., BraTS-GLI-00005-100)")
    patient_name: Optional[str] = Field(None, description="Optional display name")


class PatientCreate(PatientBase):
    """
    Schema for creating a new patient record.

    Example:
        {
            "patient_id": "BraTS-GLI-00005-100",
            "patient_name": "Subject 5"
        }
    """

    pass


class PatientResponse(PatientBase):
    """
    Schema for patient record response.

    Includes all patient fields plus metadata.
    """

    created_at: datetime = Field(..., description="Record creation timestamp")

    model_config = ConfigDict(from_attributes=True)


class PatientListResponse(BaseModel):
    """
    Schema for paginated patient list response.

    Example:
        {
            "count": 100,
            "patients": [...]
        }
    """

    count: int = Field(..., description="Total number of patients")
    patients: list[PatientResponse] = Field(..., description="List of patient records")


# ==================== Study Schemas ====================

class StudyBase(BaseModel):
    """Base schema with common study fields."""

    study_id: str = Field(..., description="Unique study identifier")
    patient_id: str = Field(..., description="Parent patient ID")
    study_date: Optional[datetime] = Field(None, description="Date of imaging study")
    study_description: Optional[str] = Field(None, description="Human-readable description")


class StudyCreate(BaseModel):
    """
    Schema for creating a new study record.

    Note: study_id is generated server-side if not provided.

    Example:
        {
            "patient_id": "BraTS-GLI-00005-100",
            "study_date": "2026-01-20",
            "study_description": "Brain MRI with segmentation"
        }
    """

    patient_id: str = Field(..., description="Parent patient ID")
    study_id: Optional[str] = Field(None, description="Study ID (auto-generated if not provided)")
    study_date: Optional[datetime] = Field(None, description="Date of imaging study")
    study_description: Optional[str] = Field(None, description="Human-readable description")
    dicom_study_uid: Optional[str] = Field(None, description="Original DICOM StudyInstanceUID")


class StudyResponse(StudyBase):
    """
    Schema for study record response.

    Basic study information without nested series.
    """

    dicom_study_uid: Optional[str] = Field(None, description="Original DICOM StudyInstanceUID")
    created_at: datetime = Field(..., description="Record creation timestamp")
    has_segmentation: bool = Field(False, description="Whether study has segmentation data")

    model_config = ConfigDict(from_attributes=True)


class StudyListResponse(BaseModel):
    """
    Schema for paginated study list response.

    Example:
        {
            "studies": [
                {
                    "study_id": "study_xyz",
                    "patient_id": "BraTS-GLI-00005-100",
                    "study_date": "2026-01-20",
                    "description": "Brain MRI with segmentation",
                    "series": [...],
                    "has_segmentation": true
                }
            ]
        }
    """

    studies: list["StudyWithSeriesResponse"] = Field(..., description="List of studies with series")


# ==================== Series Schemas ====================

class SeriesBase(BaseModel):
    """Base schema with common series fields."""

    series_id: str = Field(..., description="Unique series identifier")
    modality: str = Field(..., description="DICOM modality (MR, CT, SEG)")
    modality_type: Optional[str] = Field(None, description="Specific type (t1n, t1c, t2w, t2f)")
    series_description: Optional[str] = Field(None, description="Human-readable description")


class SeriesCreate(BaseModel):
    """
    Schema for creating a new series record.

    Example:
        {
            "study_id": "study_xyz",
            "modality": "MR",
            "modality_type": "t1c",
            "series_description": "T1-weighted with contrast"
        }
    """

    study_id: str = Field(..., description="Parent study ID")
    series_id: Optional[str] = Field(None, description="Series ID (auto-generated if not provided)")
    modality: str = Field(..., description="DICOM modality (MR, CT, SEG)")
    modality_type: Optional[str] = Field(None, description="Specific type (t1n, t1c, t2w, t2f)")
    series_description: Optional[str] = Field(None, description="Human-readable description")
    dicom_series_uid: Optional[str] = Field(None, description="Original DICOM SeriesInstanceUID")


class SeriesResponse(SeriesBase):
    """
    Schema for series record response.

    Full series information including metadata.
    """

    study_id: str = Field(..., description="Parent study ID")
    dicom_series_uid: Optional[str] = Field(None, description="Original DICOM SeriesInstanceUID")
    created_at: datetime = Field(..., description="Record creation timestamp")

    model_config = ConfigDict(from_attributes=True)


class VolumeInSeriesResponse(BaseModel):
    """
    Schema for volume when nested in series response.

    Minimal volume info needed for selection in the UI. The shape is the stored
    array shape (file storage order); the volume metadata endpoint gives the
    shape in display orientation.
    """

    volume_id: str = Field(..., description="Unique volume identifier")
    shape_x: int = Field(..., description="Stored array size along axis 0 in voxels")
    shape_y: int = Field(..., description="Stored array size along axis 1 in voxels")
    shape_z: int = Field(..., description="Stored array size along axis 2 in voxels")
    is_segmentation: bool = Field(False, description="Whether this is a segmentation mask")
    segmentation_id: Optional[str] = Field(None, description="Linked segmentation volume ID")

    model_config = ConfigDict(from_attributes=True)


class SeriesInStudyResponse(BaseModel):
    """
    Schema for series when nested in study response (GET /api/studies).

    Example:
        {
            "series_id": "series_001",
            "modality": "MR",
            "modality_type": "t1n",
            "description": "T1-weighted",
            "num_instances": 155,
            "volumes": [...]
        }
    """

    series_id: str = Field(..., description="Unique series identifier")
    modality: str = Field(..., description="DICOM modality")
    modality_type: Optional[str] = Field(None, description="Specific modality type")
    description: Optional[str] = Field(None, description="Series description")
    num_instances: int = Field(0, description="Number of slices/instances")
    volumes: list[VolumeInSeriesResponse] = Field(default_factory=list, description="Volumes in series")

    model_config = ConfigDict(from_attributes=True)


class PatientInStudyResponse(BaseModel):
    """Schema for patient info when nested in study response."""

    patient_id: str = Field(..., description="Patient identifier")
    patient_name: Optional[str] = Field(None, description="Patient display name")

    model_config = ConfigDict(from_attributes=True)


class StudyWithSeriesResponse(BaseModel):
    """
    Schema for study with nested series list.
    """

    study_id: str = Field(..., description="Unique study identifier")
    patient_id: str = Field(..., description="Parent patient ID")
    patient: Optional[PatientInStudyResponse] = Field(None, description="Patient info")
    study_date: Optional[datetime] = Field(None, description="Date of imaging study")
    description: Optional[str] = Field(None, description="Study description")
    series: list[SeriesInStudyResponse] = Field(default_factory=list, description="List of series")
    has_segmentation: bool = Field(False, description="Whether study has segmentation")

    model_config = ConfigDict(from_attributes=True)


# ==================== Volume Schemas ====================

class VolumeBase(BaseModel):
    """Base schema with common volume fields."""

    volume_id: str = Field(..., description="Unique volume identifier")
    file_path: str = Field(..., description="Path to volume file on disk")
    file_format: str = Field(..., description="File format (nifti, dicom)")


class VolumeCreate(BaseModel):
    """
    Schema for creating a new volume record.

    All geometry fields are extracted from the NIfTI file during upload.

    Example:
        {
            "series_id": "series_001",
            "file_path": "/data/volumes/subject_001_t1c.nii.gz",
            "file_format": "nifti",
            "shape_x": 240,
            "shape_y": 240,
            "shape_z": 155,
            "spacing_x": 1.0,
            "spacing_y": 1.0,
            "spacing_z": 1.0,
            "data_type": "float32",
            "min_value": 0.0,
            "max_value": 4095.0
        }
    """

    series_id: str = Field(..., description="Parent series ID")
    volume_id: Optional[str] = Field(None, description="Volume ID (auto-generated if not provided)")
    file_path: str = Field(..., description="Path to volume file")
    file_format: str = Field("nifti", description="File format (nifti, dicom)")

    # Shape (required)
    shape_x: int = Field(..., description="Volume width in voxels")
    shape_y: int = Field(..., description="Volume height in voxels")
    shape_z: int = Field(..., description="Volume depth in voxels")

    # Spacing (optional, from affine)
    spacing_x: Optional[float] = Field(None, description="X voxel spacing in mm")
    spacing_y: Optional[float] = Field(None, description="Y voxel spacing in mm")
    spacing_z: Optional[float] = Field(None, description="Z voxel spacing in mm")

    # Origin (optional, from affine)
    origin_x: Optional[float] = Field(None, description="X origin in mm")
    origin_y: Optional[float] = Field(None, description="Y origin in mm")
    origin_z: Optional[float] = Field(None, description="Z origin in mm")

    # Data properties
    data_type: Optional[str] = Field(None, description="NumPy dtype (float32, uint16)")
    min_value: Optional[float] = Field(None, description="Minimum voxel value")
    max_value: Optional[float] = Field(None, description="Maximum voxel value")

    # Segmentation linkage
    segmentation_id: Optional[str] = Field(None, description="Linked segmentation volume ID")
    is_segmentation: bool = Field(False, description="Whether this is a segmentation mask")


class VolumeResponse(VolumeBase):
    """
    Schema for volume record response.

    Full volume information including geometry.
    """

    series_id: str = Field(..., description="Parent series ID")
    shape_x: int = Field(..., description="Volume width in voxels")
    shape_y: int = Field(..., description="Volume height in voxels")
    shape_z: int = Field(..., description="Volume depth in voxels")
    spacing_x: Optional[float] = Field(None, description="X voxel spacing in mm")
    spacing_y: Optional[float] = Field(None, description="Y voxel spacing in mm")
    spacing_z: Optional[float] = Field(None, description="Z voxel spacing in mm")
    origin_x: Optional[float] = Field(None, description="X origin in mm")
    origin_y: Optional[float] = Field(None, description="Y origin in mm")
    origin_z: Optional[float] = Field(None, description="Z origin in mm")
    data_type: Optional[str] = Field(None, description="NumPy dtype")
    min_value: Optional[float] = Field(None, description="Minimum voxel value")
    max_value: Optional[float] = Field(None, description="Maximum voxel value")
    segmentation_id: Optional[str] = Field(None, description="Linked segmentation volume ID")
    is_segmentation: bool = Field(False, description="Whether this is a segmentation mask")
    created_at: datetime = Field(..., description="Record creation timestamp")

    model_config = ConfigDict(from_attributes=True)


class VolumeMetadataResponse(BaseModel):
    """
    Schema for volume metadata endpoint response
    (GET /api/volumes/{volume_id}/metadata).

    Geometry is given in display orientation, the one the slice endpoint serves
    (see DISPLAY_AXCODES in services/volume_service.py): axis 0 counts sagittal
    slices from patient Right to Left, axis 1 coronal slices from Posterior to
    Anterior, axis 2 axial slices from Inferior to Superior.

    Example:
        {
            "volume_id": "vol_abc123",
            "study_id": "study_xyz",
            "series_id": "series_001",
            "modality": "MR",
            "modality_type": "t1c",
            "shape": [240, 240, 155],
            "spacing": [1.0, 1.0, 1.0],
            "origin": [120.0, -120.0, -77.5],
            "direction_cosines": [-1, 0, 0, 0, 1, 0, 0, 0, 1],
            "data_type": "float32",
            "min_value": 0.0,
            "max_value": 4095.0,
            "window_center": 2048.0,
            "window_width": 4096.0,
            "has_segmentation": true,
            "segmentation_id": "seg_def456"
        }
    """

    volume_id: str = Field(..., description="Unique volume identifier")
    study_id: str = Field(..., description="Parent study ID")
    series_id: str = Field(..., description="Parent series ID")
    modality: str = Field(..., description="DICOM modality (MR, CT, SEG)")
    modality_type: Optional[str] = Field(None, description="Specific modality type")

    # Geometry as arrays, in display axis order (sagittal, coronal, axial)
    shape: list[int] = Field(
        ..., description="Number of [sagittal, coronal, axial] slices"
    )
    spacing: list[float] = Field(
        ..., description="Slice spacing along [sagittal, coronal, axial] in mm"
    )
    origin: list[float] = Field(
        ..., description="World position (RAS+, mm) of the voxel at slice index [0, 0, 0]"
    )
    direction_cosines: list[float] = Field(
        default=[1, 0, 0, 0, 1, 0, 0, 0, 1],
        description=(
            "Unit direction (RAS+ world) of increasing sagittal, then coronal, then "
            "axial slice index (9 values)"
        ),
    )

    # Data properties
    data_type: str = Field(..., description="NumPy dtype (float32, uint16)")
    min_value: float = Field(..., description="Minimum voxel value")
    max_value: float = Field(..., description="Maximum voxel value")

    # Windowing defaults (calculated from data range)
    window_center: float = Field(..., description="Default window center")
    window_width: float = Field(..., description="Default window width")

    # Segmentation linkage
    has_segmentation: bool = Field(False, description="Whether this volume has segmentation")
    segmentation_id: Optional[str] = Field(None, description="Linked segmentation volume ID")


# ==================== Segmentation Label Schemas ====================

class SegmentationLabelBase(BaseModel):
    """Base schema with common segmentation label fields."""

    label_value: int = Field(..., description="Integer value in segmentation mask")
    label_name: str = Field(..., description="Semantic label name (NETC, SNFH, ET, RC)")
    color_hex: str = Field(..., description="Hex color code (#RRGGBB)")
    opacity: float = Field(0.6, ge=0.0, le=1.0, description="Overlay opacity (0.0-1.0)")


class SegmentationLabelCreate(SegmentationLabelBase):
    """
    Schema for creating a new segmentation label record.

    Example:
        {
            "volume_id": "seg_def456",
            "label_value": 1,
            "label_name": "NETC",
            "color_hex": "#00FF00",
            "opacity": 0.6
        }
    """

    volume_id: str = Field(..., description="Parent segmentation volume ID")


class SegmentationLabelResponse(SegmentationLabelBase):
    """
    Schema for segmentation label record response.
    """

    id: int = Field(..., description="Auto-generated label ID")
    volume_id: str = Field(..., description="Parent segmentation volume ID")

    model_config = ConfigDict(from_attributes=True)


class SegmentationColormapResponse(BaseModel):
    """
    Schema for segmentation colormap endpoint response
    (GET /api/segmentations/{seg_id}/colormap).

    Example:
        {
            "segments": [
                {"label": 1, "name": "NETC", "color": "#00FF00", "opacity": 0.6},
                {"label": 2, "name": "SNFH", "color": "#FFFF00", "opacity": 0.6},
                {"label": 3, "name": "ET", "color": "#FF0000", "opacity": 0.6},
                {"label": 4, "name": "RC", "color": "#0000FF", "opacity": 0.6}
            ]
        }
    """

    class SegmentInfo(BaseModel):
        """Individual segment information."""

        label: int = Field(..., description="Integer label value")
        name: str = Field(..., description="Semantic label name")
        color: str = Field(..., description="Hex color code")
        opacity: float = Field(..., description="Default opacity")

    segments: list[SegmentInfo] = Field(..., description="List of segment definitions")


# ==================== Forward Reference Resolution ====================

# Required for Pydantic to resolve forward references in nested models
StudyListResponse.model_rebuild()
