"""
Metadata service for CRUD operations on viewer database entities.

Provides async methods for creating, reading, updating, and deleting:
- Patients
- Studies
- Series
- Volumes
- Segmentation Labels

This service handles all database operations for the metadata storage layer.

Usage:
    from services.metadata import MetadataService

    async with async_session_factory() as session:
        service = MetadataService(session)
        patient = await service.create_patient(PatientCreate(patient_id="BraTS-001"))
        studies = await service.get_studies_for_patient("BraTS-001")
"""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from models.database import (
    Patient,
    Study,
    Series,
    Volume,
    SegmentationLabel,
    BRATS_DEFAULT_LABELS,
)
from models.schemas import (
    PatientCreate,
    PatientResponse,
    PatientInStudyResponse,
    StudyCreate,
    StudyResponse,
    StudyWithSeriesResponse,
    SeriesCreate,
    SeriesResponse,
    SeriesInStudyResponse,
    VolumeCreate,
    VolumeResponse,
    VolumeMetadataResponse,
    VolumeInSeriesResponse,
    SegmentationLabelCreate,
    SegmentationLabelResponse,
    SegmentationColormapResponse,
)


def _generate_id(prefix: str = "") -> str:
    """
    Generate a unique identifier with optional prefix.

    Args:
        prefix: Optional prefix for the ID (e.g., "study_", "vol_").

    Returns:
        Unique identifier string.
    """
    return f"{prefix}{uuid.uuid4().hex[:12]}"


class MetadataService:
    """
    Service class for metadata CRUD operations.

    Provides async methods for all database operations on viewer entities.
    Designed to be used with FastAPI dependency injection.

    Attributes:
        db: AsyncSession for database operations.
    """

    def __init__(self, db: AsyncSession) -> None:
        """
        Initialize the metadata service.

        Args:
            db: Async database session from dependency injection.
        """
        self.db = db

    # ==================== Patient Operations ====================

    async def create_patient(self, patient_data: PatientCreate) -> Patient:
        """
        Create a new patient record.

        Args:
            patient_data: Patient creation data.

        Returns:
            Created Patient object.

        Raises:
            ValueError: If patient_id already exists.
        """
        # Check if patient already exists
        existing = await self.get_patient(patient_data.patient_id)
        if existing:
            raise ValueError(f"Patient {patient_data.patient_id} already exists")

        patient = Patient(
            patient_id=patient_data.patient_id,
            patient_name=patient_data.patient_name,
        )
        self.db.add(patient)
        await self.db.flush()
        await self.db.refresh(patient)
        return patient

    async def get_patient(self, patient_id: str) -> Optional[Patient]:
        """
        Get a patient by ID.

        Args:
            patient_id: Patient identifier.

        Returns:
            Patient object or None if not found.
        """
        result = await self.db.execute(
            select(Patient).where(Patient.patient_id == patient_id)
        )
        return result.scalar_one_or_none()

    async def get_or_create_patient(self, patient_data: PatientCreate) -> tuple[Patient, bool]:
        """
        Get existing patient or create new one.

        Args:
            patient_data: Patient creation data.

        Returns:
            Tuple of (Patient object, created flag).
        """
        existing = await self.get_patient(patient_data.patient_id)
        if existing:
            return existing, False

        patient = await self.create_patient(patient_data)
        return patient, True

    async def list_patients(
        self, limit: int = 100, offset: int = 0
    ) -> tuple[list[Patient], int]:
        """
        List all patients with pagination.

        Args:
            limit: Maximum number of records to return.
            offset: Number of records to skip.

        Returns:
            Tuple of (list of Patient objects, total count).
        """
        # Get total count
        count_result = await self.db.execute(select(func.count(Patient.patient_id)))
        total_count = count_result.scalar_one()

        # Get paginated results
        result = await self.db.execute(
            select(Patient)
            .order_by(Patient.patient_id)
            .offset(offset)
            .limit(limit)
        )
        patients = list(result.scalars().all())

        return patients, total_count

    async def delete_patient(self, patient_id: str) -> bool:
        """
        Delete a patient and all associated data.

        Args:
            patient_id: Patient identifier.

        Returns:
            True if deleted, False if not found.
        """
        patient = await self.get_patient(patient_id)
        if not patient:
            return False

        await self.db.delete(patient)
        await self.db.flush()
        return True

    # ==================== Study Operations ====================

    async def create_study(self, study_data: StudyCreate) -> Study:
        """
        Create a new study record.

        Args:
            study_data: Study creation data.

        Returns:
            Created Study object.

        Raises:
            ValueError: If patient_id doesn't exist.
        """
        # Verify patient exists
        patient = await self.get_patient(study_data.patient_id)
        if not patient:
            raise ValueError(f"Patient {study_data.patient_id} not found")

        study_id = study_data.study_id or _generate_id("study_")

        study = Study(
            study_id=study_id,
            patient_id=study_data.patient_id,
            study_date=study_data.study_date,
            study_description=study_data.study_description,
            dicom_study_uid=study_data.dicom_study_uid,
        )
        self.db.add(study)
        await self.db.flush()
        await self.db.refresh(study)
        return study

    async def get_study(self, study_id: str) -> Optional[Study]:
        """
        Get a study by ID.

        Args:
            study_id: Study identifier.

        Returns:
            Study object or None if not found.
        """
        result = await self.db.execute(
            select(Study)
            .options(selectinload(Study.series_list))
            .where(Study.study_id == study_id)
        )
        return result.scalar_one_or_none()

    async def get_studies_for_patient(self, patient_id: str) -> list[StudyWithSeriesResponse]:
        """
        Get all studies for a patient with series information.

        Builds the response of GET /api/studies. Volume shapes are the stored
        array dimensions (file storage order), as recorded at upload.

        Args:
            patient_id: Patient identifier.

        Returns:
            List of StudyWithSeriesResponse objects.
        """
        # Get patient info
        patient = await self.get_patient(patient_id)
        patient_info = None
        if patient:
            patient_info = PatientInStudyResponse(
                patient_id=patient.patient_id,
                patient_name=patient.patient_name,
            )

        result = await self.db.execute(
            select(Study)
            .options(
                selectinload(Study.series_list).selectinload(Series.volumes)
            )
            .where(Study.patient_id == patient_id)
            .order_by(Study.study_date.desc())
        )
        studies = result.scalars().all()

        response_list = []
        for study in studies:
            # Build series list
            series_list = []
            has_segmentation = False

            for series in study.series_list:
                # Build volumes list
                volumes_list = []
                num_instances = 0

                for vol in series.volumes:
                    num_instances = vol.shape_z  # Number of slices
                    volumes_list.append(VolumeInSeriesResponse(
                        volume_id=vol.volume_id,
                        shape_x=vol.shape_x,
                        shape_y=vol.shape_y,
                        shape_z=vol.shape_z,
                        is_segmentation=vol.is_segmentation,
                        segmentation_id=vol.segmentation_id,
                    ))

                if series.modality == "SEG":
                    has_segmentation = True

                series_list.append(SeriesInStudyResponse(
                    series_id=series.series_id,
                    modality=series.modality,
                    modality_type=series.modality_type,
                    description=series.series_description,
                    num_instances=num_instances,
                    volumes=volumes_list,
                ))

            response_list.append(StudyWithSeriesResponse(
                study_id=study.study_id,
                patient_id=study.patient_id,
                patient=patient_info,
                study_date=study.study_date,
                description=study.study_description,
                series=series_list,
                has_segmentation=has_segmentation,
            ))

        return response_list

    async def delete_study(self, study_id: str) -> bool:
        """
        Delete a study and all associated data.

        Args:
            study_id: Study identifier.

        Returns:
            True if deleted, False if not found.
        """
        study = await self.get_study(study_id)
        if not study:
            return False

        await self.db.delete(study)
        await self.db.flush()
        return True

    # ==================== Series Operations ====================

    async def create_series(self, series_data: SeriesCreate) -> Series:
        """
        Create a new series record.

        Args:
            series_data: Series creation data.

        Returns:
            Created Series object.

        Raises:
            ValueError: If study_id doesn't exist.
        """
        # Verify study exists
        study = await self.get_study(series_data.study_id)
        if not study:
            raise ValueError(f"Study {series_data.study_id} not found")

        series_id = series_data.series_id or _generate_id("series_")

        series = Series(
            series_id=series_id,
            study_id=series_data.study_id,
            modality=series_data.modality,
            modality_type=series_data.modality_type,
            series_description=series_data.series_description,
            dicom_series_uid=series_data.dicom_series_uid,
        )
        self.db.add(series)
        await self.db.flush()
        await self.db.refresh(series)
        return series

    async def get_series(self, series_id: str) -> Optional[Series]:
        """
        Get a series by ID.

        Args:
            series_id: Series identifier.

        Returns:
            Series object or None if not found.
        """
        result = await self.db.execute(
            select(Series)
            .options(selectinload(Series.volumes))
            .where(Series.series_id == series_id)
        )
        return result.scalar_one_or_none()

    async def get_series_for_study(self, study_id: str) -> list[Series]:
        """
        Get all series for a study.

        Args:
            study_id: Study identifier.

        Returns:
            List of Series objects.
        """
        result = await self.db.execute(
            select(Series)
            .options(selectinload(Series.volumes))
            .where(Series.study_id == study_id)
            .order_by(Series.modality, Series.modality_type)
        )
        return list(result.scalars().all())

    async def delete_series(self, series_id: str) -> bool:
        """
        Delete a series and all associated data.

        Args:
            series_id: Series identifier.

        Returns:
            True if deleted, False if not found.
        """
        series = await self.get_series(series_id)
        if not series:
            return False

        await self.db.delete(series)
        await self.db.flush()
        return True

    # ==================== Volume Operations ====================

    async def create_volume(
        self, volume_data: VolumeCreate, add_default_labels: bool = False
    ) -> Volume:
        """
        Create a new volume record.

        Args:
            volume_data: Volume creation data.
            add_default_labels: If True and volume is segmentation, add BraTS labels.

        Returns:
            Created Volume object.

        Raises:
            ValueError: If series_id doesn't exist.
        """
        # Verify series exists
        series = await self.get_series(volume_data.series_id)
        if not series:
            raise ValueError(f"Series {volume_data.series_id} not found")

        volume_id = volume_data.volume_id or _generate_id("vol_")

        volume = Volume(
            volume_id=volume_id,
            series_id=volume_data.series_id,
            file_path=volume_data.file_path,
            file_format=volume_data.file_format,
            shape_x=volume_data.shape_x,
            shape_y=volume_data.shape_y,
            shape_z=volume_data.shape_z,
            spacing_x=volume_data.spacing_x,
            spacing_y=volume_data.spacing_y,
            spacing_z=volume_data.spacing_z,
            origin_x=volume_data.origin_x,
            origin_y=volume_data.origin_y,
            origin_z=volume_data.origin_z,
            data_type=volume_data.data_type,
            min_value=volume_data.min_value,
            max_value=volume_data.max_value,
            segmentation_id=volume_data.segmentation_id,
            is_segmentation=volume_data.is_segmentation,
        )
        self.db.add(volume)
        await self.db.flush()
        await self.db.refresh(volume)

        # Add default BraTS labels if this is a segmentation
        if add_default_labels and volume_data.is_segmentation:
            for label_config in BRATS_DEFAULT_LABELS:
                label = SegmentationLabel(
                    volume_id=volume_id,
                    **label_config,
                )
                self.db.add(label)
            await self.db.flush()

        return volume

    async def get_volume(self, volume_id: str) -> Optional[Volume]:
        """
        Get a volume by ID.

        Args:
            volume_id: Volume identifier.

        Returns:
            Volume object or None if not found.
        """
        result = await self.db.execute(
            select(Volume)
            .options(selectinload(Volume.segmentation_labels))
            .where(Volume.volume_id == volume_id)
        )
        return result.scalar_one_or_none()

    async def get_volume_metadata(self, volume_id: str) -> Optional[VolumeMetadataResponse]:
        """
        Get volume metadata in API response format.

        Geometry comes from the database record and is in file storage order. The
        volumes router replaces it with the display-oriented geometry read from
        the file before answering GET /api/volumes/{volume_id}/metadata.

        Args:
            volume_id: Volume identifier.

        Returns:
            VolumeMetadataResponse or None if not found.
        """
        volume = await self.get_volume(volume_id)
        if not volume:
            return None

        # Get series and study info
        series = await self.get_series(volume.series_id)
        if not series:
            return None

        # Calculate windowing defaults from data range
        min_val = volume.min_value or 0.0
        max_val = volume.max_value or 1.0
        window_width = max_val - min_val
        window_center = min_val + (window_width / 2)

        return VolumeMetadataResponse(
            volume_id=volume.volume_id,
            study_id=series.study_id,
            series_id=volume.series_id,
            modality=series.modality,
            modality_type=series.modality_type,
            shape=[volume.shape_x, volume.shape_y, volume.shape_z],
            spacing=[
                volume.spacing_x or 1.0,
                volume.spacing_y or 1.0,
                volume.spacing_z or 1.0,
            ],
            origin=[
                volume.origin_x or 0.0,
                volume.origin_y or 0.0,
                volume.origin_z or 0.0,
            ],
            # Not stored in the database; placeholder until read from the file
            direction_cosines=[1, 0, 0, 0, 1, 0, 0, 0, 1],
            data_type=volume.data_type or "float32",
            min_value=min_val,
            max_value=max_val,
            window_center=window_center,
            window_width=window_width,
            has_segmentation=volume.segmentation_id is not None,
            segmentation_id=volume.segmentation_id,
        )

    async def get_volumes_for_series(self, series_id: str) -> list[Volume]:
        """
        Get all volumes for a series.

        Args:
            series_id: Series identifier.

        Returns:
            List of Volume objects.
        """
        result = await self.db.execute(
            select(Volume)
            .where(Volume.series_id == series_id)
            .order_by(Volume.created_at)
        )
        return list(result.scalars().all())

    async def link_segmentation(self, volume_id: str, segmentation_id: str) -> bool:
        """
        Link a segmentation volume to an image volume.

        Args:
            volume_id: Image volume ID.
            segmentation_id: Segmentation volume ID.

        Returns:
            True if linked successfully, False if volumes not found.
        """
        volume = await self.get_volume(volume_id)
        segmentation = await self.get_volume(segmentation_id)

        if not volume or not segmentation:
            return False

        volume.segmentation_id = segmentation_id
        await self.db.flush()
        return True

    async def delete_volume(self, volume_id: str) -> bool:
        """
        Delete a volume and associated labels.

        Args:
            volume_id: Volume identifier.

        Returns:
            True if deleted, False if not found.
        """
        volume = await self.get_volume(volume_id)
        if not volume:
            return False

        await self.db.delete(volume)
        await self.db.flush()
        return True

    # ==================== Segmentation Label Operations ====================

    async def create_segmentation_label(
        self, label_data: SegmentationLabelCreate
    ) -> SegmentationLabel:
        """
        Create a new segmentation label record.

        Args:
            label_data: Label creation data.

        Returns:
            Created SegmentationLabel object.

        Raises:
            ValueError: If volume_id doesn't exist or isn't a segmentation.
        """
        volume = await self.get_volume(label_data.volume_id)
        if not volume:
            raise ValueError(f"Volume {label_data.volume_id} not found")
        if not volume.is_segmentation:
            raise ValueError(f"Volume {label_data.volume_id} is not a segmentation")

        label = SegmentationLabel(
            volume_id=label_data.volume_id,
            label_value=label_data.label_value,
            label_name=label_data.label_name,
            color_hex=label_data.color_hex,
            opacity=label_data.opacity,
        )
        self.db.add(label)
        await self.db.flush()
        await self.db.refresh(label)
        return label

    async def get_segmentation_colormap(
        self, segmentation_id: str
    ) -> Optional[SegmentationColormapResponse]:
        """
        Get colormap for a segmentation volume.

        Args:
            segmentation_id: Segmentation volume ID.

        Returns:
            SegmentationColormapResponse or None if not found.
        """
        volume = await self.get_volume(segmentation_id)
        if not volume or not volume.is_segmentation:
            return None

        segments = [
            SegmentationColormapResponse.SegmentInfo(
                label=label.label_value,
                name=label.label_name,
                color=label.color_hex,
                opacity=label.opacity,
            )
            for label in volume.segmentation_labels
        ]

        return SegmentationColormapResponse(segments=segments)

    async def update_label_color(
        self, segmentation_id: str, label_value: int, color_hex: str
    ) -> bool:
        """
        Update color for a specific label.

        Args:
            segmentation_id: Segmentation volume ID.
            label_value: Integer label value to update.
            color_hex: New hex color code.

        Returns:
            True if updated, False if not found.
        """
        result = await self.db.execute(
            select(SegmentationLabel)
            .where(SegmentationLabel.volume_id == segmentation_id)
            .where(SegmentationLabel.label_value == label_value)
        )
        label = result.scalar_one_or_none()

        if not label:
            return False

        label.color_hex = color_hex
        await self.db.flush()
        return True

    async def update_label_opacity(
        self, segmentation_id: str, label_value: int, opacity: float
    ) -> bool:
        """
        Update opacity for a specific label.

        Args:
            segmentation_id: Segmentation volume ID.
            label_value: Integer label value to update.
            opacity: New opacity value (0.0-1.0).

        Returns:
            True if updated, False if not found.
        """
        result = await self.db.execute(
            select(SegmentationLabel)
            .where(SegmentationLabel.volume_id == segmentation_id)
            .where(SegmentationLabel.label_value == label_value)
        )
        label = result.scalar_one_or_none()

        if not label:
            return False

        label.opacity = max(0.0, min(1.0, opacity))  # Clamp to valid range
        await self.db.flush()
        return True

    # ==================== Bulk Operations ====================

    async def create_full_study(
        self,
        patient_id: str,
        patient_name: Optional[str],
        study_description: str,
        modalities: list[dict],
        segmentation: Optional[dict] = None,
    ) -> tuple[Patient, Study, list[Series], list[Volume]]:
        """
        Create a complete study with all related entities.

        Convenience method for uploading a new BraTS subject with all modalities.

        Args:
            patient_id: Patient identifier (e.g., BraTS-GLI-00005-100).
            patient_name: Optional display name.
            study_description: Study description.
            modalities: List of dicts with modality info and volume data.
            segmentation: Optional dict with segmentation volume data.

        Returns:
            Tuple of (Patient, Study, list of Series, list of Volumes).

        Example:
            patient, study, series_list, volumes = await service.create_full_study(
                patient_id="BraTS-GLI-00005-100",
                patient_name="Subject 5",
                study_description="Brain MRI with tumor",
                modalities=[
                    {"modality_type": "t1n", "file_path": "...", "shape": [240,240,155], ...},
                    {"modality_type": "t1c", "file_path": "...", "shape": [240,240,155], ...},
                ],
                segmentation={"file_path": "...", "shape": [240,240,155], ...},
            )
        """
        # Create or get patient
        patient, _ = await self.get_or_create_patient(
            PatientCreate(patient_id=patient_id, patient_name=patient_name)
        )

        # Create study
        study = await self.create_study(
            StudyCreate(
                patient_id=patient_id,
                study_date=datetime.now(),
                study_description=study_description,
            )
        )

        series_list = []
        volumes = []
        segmentation_volume = None

        # Create segmentation first (so we can link to it)
        if segmentation:
            seg_series = await self.create_series(
                SeriesCreate(
                    study_id=study.study_id,
                    modality="SEG",
                    modality_type=None,
                    series_description="Tumor Segmentation",
                )
            )
            series_list.append(seg_series)

            seg_volume = await self.create_volume(
                VolumeCreate(
                    series_id=seg_series.series_id,
                    file_path=segmentation["file_path"],
                    file_format=segmentation.get("file_format", "nifti"),
                    shape_x=segmentation["shape"][0],
                    shape_y=segmentation["shape"][1],
                    shape_z=segmentation["shape"][2],
                    spacing_x=segmentation.get("spacing", [1, 1, 1])[0],
                    spacing_y=segmentation.get("spacing", [1, 1, 1])[1],
                    spacing_z=segmentation.get("spacing", [1, 1, 1])[2],
                    origin_x=segmentation.get("origin", [0, 0, 0])[0],
                    origin_y=segmentation.get("origin", [0, 0, 0])[1],
                    origin_z=segmentation.get("origin", [0, 0, 0])[2],
                    data_type=segmentation.get("data_type", "uint8"),
                    min_value=segmentation.get("min_value", 0),
                    max_value=segmentation.get("max_value", 4),
                    is_segmentation=True,
                ),
                add_default_labels=True,
            )
            volumes.append(seg_volume)
            segmentation_volume = seg_volume

        # Create MR series and volumes
        modality_descriptions = {
            "t1n": "T1-weighted",
            "t1c": "T1-weighted with contrast",
            "t2w": "T2-weighted",
            "t2f": "T2-FLAIR",
        }

        for mod_data in modalities:
            modality_type = mod_data["modality_type"]

            series = await self.create_series(
                SeriesCreate(
                    study_id=study.study_id,
                    modality="MR",
                    modality_type=modality_type,
                    series_description=modality_descriptions.get(
                        modality_type, f"MR {modality_type}"
                    ),
                )
            )
            series_list.append(series)

            volume = await self.create_volume(
                VolumeCreate(
                    series_id=series.series_id,
                    file_path=mod_data["file_path"],
                    file_format=mod_data.get("file_format", "nifti"),
                    shape_x=mod_data["shape"][0],
                    shape_y=mod_data["shape"][1],
                    shape_z=mod_data["shape"][2],
                    spacing_x=mod_data.get("spacing", [1, 1, 1])[0],
                    spacing_y=mod_data.get("spacing", [1, 1, 1])[1],
                    spacing_z=mod_data.get("spacing", [1, 1, 1])[2],
                    origin_x=mod_data.get("origin", [0, 0, 0])[0],
                    origin_y=mod_data.get("origin", [0, 0, 0])[1],
                    origin_z=mod_data.get("origin", [0, 0, 0])[2],
                    data_type=mod_data.get("data_type", "float32"),
                    min_value=mod_data.get("min_value"),
                    max_value=mod_data.get("max_value"),
                    segmentation_id=segmentation_volume.volume_id if segmentation_volume else None,
                    is_segmentation=False,
                )
            )
            volumes.append(volume)

        return patient, study, series_list, volumes
