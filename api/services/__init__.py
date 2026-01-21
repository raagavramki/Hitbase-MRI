"""
Services package for the MRI Viewer API.

Contains business logic services:
- metadata.py: CRUD operations for database entities
- volume_service.py: NIfTI volume loading and processing

Usage:
    from services.metadata import MetadataService
    from services.volume_service import VolumeService

    # Database operations
    metadata_service = MetadataService(db_session)
    patient = await metadata_service.create_patient(patient_data)

    # Volume operations
    volume_service = VolumeService()
    metadata = volume_service.process_volume_file("/path/to/volume.nii.gz")
    slice_data = volume_service.read_slice("/path/to/volume.nii.gz", 77, axis=2)
"""

from services.metadata import MetadataService
from services.volume_service import (
    VolumeService,
    VolumeMetadata,
    VolumeGeometry,
    VolumeIntensityStats,
    metadata_to_volume_create_dict,
)

__all__ = [
    "MetadataService",
    "VolumeService",
    "VolumeMetadata",
    "VolumeGeometry",
    "VolumeIntensityStats",
    "metadata_to_volume_create_dict",
]
