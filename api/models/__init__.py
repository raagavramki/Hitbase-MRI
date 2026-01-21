"""
Models package for the MRI Viewer API.

Contains:
- database.py: SQLAlchemy ORM models for database tables
- schemas.py: Pydantic models for API request/response validation

Usage:
    from models.database import Patient, Study, Series, Volume, SegmentationLabel
    from models.schemas import PatientResponse, StudyResponse, VolumeMetadataResponse
"""

from models.database import Patient, Study, Series, Volume, SegmentationLabel
from models.schemas import (
    # Patient schemas
    PatientCreate,
    PatientResponse,
    PatientListResponse,
    # Study schemas
    StudyCreate,
    StudyResponse,
    StudyListResponse,
    StudyWithSeriesResponse,
    # Series schemas
    SeriesCreate,
    SeriesResponse,
    SeriesInStudyResponse,
    # Volume schemas
    VolumeCreate,
    VolumeResponse,
    VolumeMetadataResponse,
    # Segmentation schemas
    SegmentationLabelCreate,
    SegmentationLabelResponse,
    SegmentationColormapResponse,
)

__all__ = [
    # Database models
    "Patient",
    "Study",
    "Series",
    "Volume",
    "SegmentationLabel",
    # Pydantic schemas
    "PatientCreate",
    "PatientResponse",
    "PatientListResponse",
    "StudyCreate",
    "StudyResponse",
    "StudyListResponse",
    "StudyWithSeriesResponse",
    "SeriesCreate",
    "SeriesResponse",
    "SeriesInStudyResponse",
    "VolumeCreate",
    "VolumeResponse",
    "VolumeMetadataResponse",
    "SegmentationLabelCreate",
    "SegmentationLabelResponse",
    "SegmentationColormapResponse",
]
