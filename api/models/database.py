"""
SQLAlchemy ORM models for the MRI Viewer database.

Defines the database schema:
- patients: Patient records
- studies: Study records (one study per imaging session)
- series: Series records (one series per modality: T1, T1c, T2, FLAIR, SEG)
- volumes: Volume data references (actual NIfTI file metadata)
- segmentation_labels: Segmentation label metadata (NETC, SNFH, ET, RC)

Relationships:
    Patient -> Studies (1:N)
    Study -> Series (1:N)
    Series -> Volumes (1:N, typically 1:1 for NIfTI)
    Volume -> SegmentationLabels (1:N, only for SEG volumes)
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

# Import Base from database module to avoid circular imports
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))
from database import Base


# ==================== Patient Model ====================

class Patient(Base):
    """
    Patient record in the viewer database.

    Represents a single patient/subject. For BraTS data, the patient_id
    follows the format: BraTS-{COHORT}-{ID}-{SESSION} (e.g., BraTS-GLI-00005-100).

    Attributes:
        patient_id: Primary key, unique patient identifier.
        patient_name: Optional display name for the patient.
        created_at: Timestamp when record was created.
        studies: Relationship to associated Study records.
    """

    __tablename__ = "patients"

    patient_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    patient_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # Relationships
    studies: Mapped[list["Study"]] = relationship(
        "Study", back_populates="patient", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Patient(patient_id='{self.patient_id}')>"


# ==================== Study Model ====================

class Study(Base):
    """
    Study record representing a single imaging session.

    In DICOM terms, a study is a collection of series acquired during
    one patient visit. For BraTS, typically one study contains 4 MR
    modalities plus an optional segmentation.

    Attributes:
        study_id: Primary key, unique study identifier (generated UUID).
        patient_id: Foreign key to Patient.
        study_date: Date of the imaging study.
        study_description: Human-readable description.
        dicom_study_uid: Original DICOM StudyInstanceUID if imported from DICOM.
        created_at: Timestamp when record was created.
        patient: Relationship to parent Patient.
        series_list: Relationship to associated Series records.
    """

    __tablename__ = "studies"

    study_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    patient_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False
    )
    study_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    study_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dicom_study_uid: Mapped[Optional[str]] = mapped_column(
        String(255), unique=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # Relationships
    patient: Mapped["Patient"] = relationship("Patient", back_populates="studies")
    series_list: Mapped[list["Series"]] = relationship(
        "Series", back_populates="study", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Study(study_id='{self.study_id}', patient_id='{self.patient_id}')>"


# ==================== Series Model ====================

class Series(Base):
    """
    Series record representing a single acquisition/modality.

    For BraTS MRI data, each series represents one of:
    - t1n: T1-weighted native
    - t1c: T1-weighted contrast-enhanced
    - t2w: T2-weighted
    - t2f: T2-FLAIR
    - seg: Segmentation mask

    Attributes:
        series_id: Primary key, unique series identifier.
        study_id: Foreign key to Study.
        modality: DICOM modality code (MR, CT, SEG).
        modality_type: Specific type within modality (t1n, t1c, t2w, t2f for MR).
        series_description: Human-readable description.
        dicom_series_uid: Original DICOM SeriesInstanceUID if imported.
        created_at: Timestamp when record was created.
        study: Relationship to parent Study.
        volumes: Relationship to associated Volume records.
    """

    __tablename__ = "series"

    series_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    study_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("studies.study_id", ondelete="CASCADE"), nullable=False
    )
    modality: Mapped[str] = mapped_column(String(16), nullable=False)  # MR, CT, SEG
    modality_type: Mapped[Optional[str]] = mapped_column(
        String(16), nullable=True
    )  # t1n, t1c, t2w, t2f
    series_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dicom_series_uid: Mapped[Optional[str]] = mapped_column(
        String(255), unique=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # Relationships
    study: Mapped["Study"] = relationship("Study", back_populates="series_list")
    volumes: Mapped[list["Volume"]] = relationship(
        "Volume", back_populates="series", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Series(series_id='{self.series_id}', modality='{self.modality}')>"


# ==================== Volume Model ====================

class Volume(Base):
    """
    Volume record representing actual image data.

    Contains metadata about the NIfTI/DICOM volume file including
    geometry information (shape, spacing, origin) needed for rendering.

    The geometry is extracted from the NIfTI affine and recorded in file storage
    order (array axes 0, 1, 2 as x, y, z), not in display orientation. The slice
    and metadata endpoints reorient from the file's affine when serving.

    Attributes:
        volume_id: Primary key, unique volume identifier.
        series_id: Foreign key to Series.
        file_path: Absolute path to the volume file on disk.
        file_format: Format of the file (nifti, dicom).
        shape_x, shape_y, shape_z: Stored array dimensions in voxels.
        spacing_x, spacing_y, spacing_z: Voxel spacing in mm along the stored axes.
        origin_x, origin_y, origin_z: World position in mm of stored voxel (0, 0, 0).
        data_type: NumPy dtype (float32, uint16, int16).
        min_value: Minimum voxel value in volume.
        max_value: Maximum voxel value in volume.
        segmentation_id: Foreign key to segmentation Volume (for MR volumes).
        is_segmentation: Whether this volume is a segmentation mask.
        created_at: Timestamp when record was created.
        series: Relationship to parent Series.
        segmentation: Relationship to linked segmentation Volume.
        segmentation_labels: Relationship to SegmentationLabel records (if SEG).
    """

    __tablename__ = "volumes"

    volume_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    series_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("series.series_id", ondelete="CASCADE"), nullable=False
    )
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)  # nifti, dicom

    # Shape (voxel dimensions)
    shape_x: Mapped[int] = mapped_column(Integer, nullable=False)
    shape_y: Mapped[int] = mapped_column(Integer, nullable=False)
    shape_z: Mapped[int] = mapped_column(Integer, nullable=False)

    # Spacing (mm per voxel)
    spacing_x: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    spacing_y: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    spacing_z: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Origin (mm, from affine matrix)
    origin_x: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    origin_y: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    origin_z: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Data properties
    data_type: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    min_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    max_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Segmentation linkage
    segmentation_id: Mapped[Optional[str]] = mapped_column(
        String(255), ForeignKey("volumes.volume_id", ondelete="SET NULL"), nullable=True
    )
    is_segmentation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # Relationships
    series: Mapped["Series"] = relationship("Series", back_populates="volumes")
    segmentation: Mapped[Optional["Volume"]] = relationship(
        "Volume",
        remote_side=[volume_id],
        foreign_keys=[segmentation_id],
    )
    segmentation_labels: Mapped[list["SegmentationLabel"]] = relationship(
        "SegmentationLabel", back_populates="volume", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Volume(volume_id='{self.volume_id}', shape=({self.shape_x}, {self.shape_y}, {self.shape_z}))>"


# ==================== SegmentationLabel Model ====================

class SegmentationLabel(Base):
    """
    Segmentation label metadata for a segmentation volume.

    Defines the mapping from integer label values to semantic names
    and display colors. For BraTS 2024 GLI (see BRATS_DEFAULT_LABELS):
    - Label 1: NETC (Non-Enhancing Tumor Core) - Green
    - Label 2: SNFH (Surrounding Non-enhancing FLAIR Hyperintensity) - Yellow
    - Label 3: ET (Enhancing Tissue) - Red
    - Label 4: RC (Resection Cavity) - Blue

    Attributes:
        id: Auto-incrementing primary key.
        volume_id: Foreign key to segmentation Volume.
        label_value: Integer value in the segmentation mask (1, 2, 3, 4).
        label_name: Semantic name (NETC, SNFH, ET, RC).
        color_hex: Hex color code for display (#FF0000, etc.).
        opacity: Default opacity for overlay (0.0 to 1.0).
        volume: Relationship to parent Volume.
    """

    __tablename__ = "segmentation_labels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    volume_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("volumes.volume_id", ondelete="CASCADE"), nullable=False
    )
    label_value: Mapped[int] = mapped_column(Integer, nullable=False)
    label_name: Mapped[str] = mapped_column(String(64), nullable=False)
    color_hex: Mapped[str] = mapped_column(String(7), nullable=False)  # #RRGGBB
    opacity: Mapped[float] = mapped_column(Float, default=0.6, nullable=False)

    # Relationships
    volume: Mapped["Volume"] = relationship("Volume", back_populates="segmentation_labels")

    def __repr__(self) -> str:
        return f"<SegmentationLabel(label_value={self.label_value}, name='{self.label_name}')>"


# ==================== Default BraTS Labels ====================

# Default segmentation label configuration for BraTS data
# Used when creating new segmentation volumes
BRATS_DEFAULT_LABELS = [
    {"label_value": 1, "label_name": "NETC", "color_hex": "#00FF00", "opacity": 0.6},
    {"label_value": 2, "label_name": "SNFH", "color_hex": "#FFFF00", "opacity": 0.6},
    {"label_value": 3, "label_name": "ET", "color_hex": "#FF0000", "opacity": 0.6},
    {"label_value": 4, "label_name": "RC", "color_hex": "#0000FF", "opacity": 0.6},
]
