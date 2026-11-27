"""
Metadata router for the MRI Viewer API.

Provides endpoints for:
- GET /studies: List studies (with optional patient filter)
- GET /studies/{id}: Get study details with series
- POST /upload: Upload NIfTI files and create database records
- DELETE /studies/{id}, /patients/{id}: Remove records and uploaded files

Notes:
- Study listing includes series information
- Upload extracts metadata and stores in SQLite
- Files are only written to, and deleted from, the upload directory

Usage:
    from routers.metadata import router
    app.include_router(router, prefix="/api")
"""

import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

import sys

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from database import get_db
from services.metadata import MetadataService
from services.volume_service import VolumeService, metadata_to_volume_create_dict
from models.schemas import (
    PatientCreate,
    PatientResponse,
    PatientListResponse,
    StudyCreate,
    StudyResponse,
    StudyListResponse,
    StudyWithSeriesResponse,
    SeriesCreate,
    VolumeCreate,
)


router = APIRouter(tags=["metadata"])

# Configuration for file storage
API_DIR = Path(__file__).parent.parent.absolute()
PROJECT_ROOT = API_DIR.parent
UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Identifiers that become part of a file or directory name under UPLOAD_DIR:
# letters, digits, dot, underscore and hyphen, not starting with a dot, 1-64 chars.
_SAFE_IDENTIFIER = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}")

# Singleton volume service
_volume_service = VolumeService()


def get_volume_service() -> VolumeService:
    """Dependency injection for VolumeService."""
    return _volume_service


def _require_safe_identifier(value: str, field: str) -> None:
    """
    Reject an identifier that is not safe to use as a path component.

    Args:
        value: Client-supplied identifier (e.g. a patient ID).
        field: Name of the field, for the error message.

    Raises:
        HTTPException 400: The identifier contains other characters than letters,
            digits, dot, underscore and hyphen, starts with a dot, or is not
            1-64 characters long.
    """
    if not _SAFE_IDENTIFIER.fullmatch(value):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid {field}: use 1-64 letters, digits, '.', '_' or '-', "
                "not starting with '.'"
            ),
        )


def _is_inside(base: Path, path: Path) -> bool:
    """
    Check that a path, once symlinks and '..' are resolved, lies strictly inside base.

    Args:
        base: Directory the path must stay in.
        path: Path to check; it does not have to exist.

    Returns:
        True if the resolved path is below the resolved base directory.
    """
    return base.resolve() in path.resolve().parents


def _require_inside(base: Path, path: Path) -> None:
    """
    Reject a path that escapes its base directory.

    Args:
        base: Directory the path must stay in.
        path: Path about to be written or deleted.

    Raises:
        HTTPException 400: The resolved path is not inside base.
    """
    if not _is_inside(base, path):
        raise HTTPException(
            status_code=400,
            detail=f"Path escapes the upload directory: {path.name}",
        )


# ==================== Patient Endpoints ====================

@router.get(
    "/patients",
    response_model=PatientListResponse,
    summary="List all patients",
    description="Returns paginated list of all patients in the database.",
)
async def list_patients(
    limit: int = Query(100, ge=1, le=1000, description="Max records to return"),
    offset: int = Query(0, ge=0, description="Records to skip"),
    db: AsyncSession = Depends(get_db),
) -> PatientListResponse:
    """
    List all patients with pagination.

    Args:
        limit: Maximum number of patients to return.
        offset: Number of patients to skip.
        db: Database session (injected).

    Returns:
        PatientListResponse with patient list and total count.
    """
    service = MetadataService(db)
    patients, total_count = await service.list_patients(limit=limit, offset=offset)

    return PatientListResponse(
        count=total_count,
        patients=[PatientResponse.model_validate(p) for p in patients],
    )


@router.get(
    "/patients/{patient_id}",
    response_model=PatientResponse,
    summary="Get patient by ID",
    description="Returns a single patient record.",
)
async def get_patient(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
) -> PatientResponse:
    """
    Get a patient by ID.

    Args:
        patient_id: Patient identifier.
        db: Database session (injected).

    Returns:
        PatientResponse with patient data.

    Raises:
        HTTPException 404: Patient not found.
    """
    service = MetadataService(db)
    patient = await service.get_patient(patient_id)

    if not patient:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")

    return PatientResponse.model_validate(patient)


# ==================== Study Endpoints ====================

@router.get(
    "/studies",
    response_model=StudyListResponse,
    summary="List studies",
    description="Returns studies with series information. Filter by patient_id.",
)
async def list_studies(
    patient_id: Optional[str] = Query(None, description="Filter by patient ID"),
    db: AsyncSession = Depends(get_db),
) -> StudyListResponse:
    """
    List studies with optional patient filter.

    Args:
        patient_id: Optional patient ID to filter by.
        db: Database session (injected).

    Returns:
        StudyListResponse with studies and their series.
    """
    service = MetadataService(db)

    if patient_id:
        # Get studies for specific patient
        studies = await service.get_studies_for_patient(patient_id)
    else:
        # Get all patients and their studies
        patients, _ = await service.list_patients(limit=1000, offset=0)
        studies = []
        for patient in patients:
            patient_studies = await service.get_studies_for_patient(patient.patient_id)
            studies.extend(patient_studies)

    return StudyListResponse(studies=studies)


@router.get(
    "/studies/{study_id}",
    response_model=StudyWithSeriesResponse,
    summary="Get study details",
    description="Returns study with series and volume information.",
)
async def get_study(
    study_id: str,
    db: AsyncSession = Depends(get_db),
) -> StudyWithSeriesResponse:
    """
    Get study details by ID.

    Args:
        study_id: Study identifier.
        db: Database session (injected).

    Returns:
        StudyWithSeriesResponse with series information.

    Raises:
        HTTPException 404: Study not found.
    """
    service = MetadataService(db)
    study = await service.get_study(study_id)

    if not study:
        raise HTTPException(status_code=404, detail=f"Study {study_id} not found")

    # Get studies for this patient and find the matching one
    studies = await service.get_studies_for_patient(study.patient_id)
    for s in studies:
        if s.study_id == study_id:
            return s

    raise HTTPException(status_code=404, detail=f"Study {study_id} not found")


# ==================== Upload Endpoints ====================

@router.post(
    "/upload",
    summary="Upload NIfTI files",
    description="Upload NIfTI files and create patient/study/series/volume records.",
)
async def upload_nifti(
    files: list[UploadFile] = File(..., description="NIfTI files to upload"),
    patient_id: str = Form(..., description="Patient identifier"),
    patient_name: Optional[str] = Form(None, description="Optional patient name"),
    study_description: Optional[str] = Form(None, description="Study description"),
    segmentation_description: Optional[str] = Form(
        None,
        max_length=120,
        description="What the mask is, e.g. 'Ground truth' or 'Model prediction'",
    ),
    db: AsyncSession = Depends(get_db),
    volume_service: VolumeService = Depends(get_volume_service),
) -> dict:
    """
    Upload NIfTI files and create database records.

    Handles multiple files for a single patient. Automatically detects
    modality from filename (t1n, t1c, t2w, t2f, seg patterns).

    Upload flow:
    1. Save to temp location
    2. Load with nibabel and extract metadata
    3. Move to permanent storage
    4. Create database records

    Args:
        files: List of NIfTI files to upload.
        patient_id: Patient identifier.
        patient_name: Optional display name.
        study_description: Optional study description.
        segmentation_description: Optional label for the mask's origin, shown by the
            viewer next to the overlay so ground truth and model output are not confused.
        db: Database session (injected).
        volume_service: Volume service (injected).

    Returns:
        Dictionary with upload results including study_id and volume_ids.

    Raises:
        HTTPException 400: Invalid patient ID, invalid file format, or a file that
            cannot be read as NIfTI.
        HTTPException 500: Processing error.
    """
    metadata_service = MetadataService(db)

    # The patient ID names the upload directory and the files in it
    _require_safe_identifier(patient_id, "patient_id")

    # Validate files
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    for f in files:
        if not (f.filename.endswith(".nii") or f.filename.endswith(".nii.gz")):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file format: {f.filename}. Expected .nii or .nii.gz"
            )

    # Create patient directory
    patient_dir = UPLOAD_DIR / patient_id
    _require_inside(UPLOAD_DIR, patient_dir)
    patient_dir.mkdir(parents=True, exist_ok=True)

    # Process each file
    processed_files = []
    modality_map = {
        "t1n": {"modality": "MR", "modality_type": "t1n", "description": "T1-weighted"},
        "t1c": {"modality": "MR", "modality_type": "t1c", "description": "T1-weighted with contrast"},
        "t2w": {"modality": "MR", "modality_type": "t2w", "description": "T2-weighted"},
        "t2f": {"modality": "MR", "modality_type": "t2f", "description": "T2-FLAIR"},
        "seg": {"modality": "SEG", "modality_type": None, "description": "Tumor Segmentation"},
    }

    try:
        for upload_file in files:
            # Detect modality from filename
            filename_lower = upload_file.filename.lower()
            detected_modality = None

            for key, modality_info in modality_map.items():
                if key in filename_lower:
                    detected_modality = modality_info
                    detected_modality["key"] = key
                    break

            if not detected_modality:
                # Default to generic MR
                detected_modality = {
                    "modality": "MR",
                    "modality_type": None,
                    "description": "MR Image",
                    "key": "unknown",
                }

            # Save to temp file first
            with tempfile.NamedTemporaryFile(delete=False, suffix=".nii.gz") as tmp:
                content = await upload_file.read()
                tmp.write(content)
                tmp_path = tmp.name

            try:
                # Extract metadata using VolumeService
                vol_metadata = volume_service.process_volume_file(tmp_path, compute_full_stats=True)

                # Move to permanent location
                final_filename = f"{patient_id}-{detected_modality['key']}.nii.gz"
                final_path = patient_dir / final_filename
                _require_inside(patient_dir, final_path)

                shutil.move(tmp_path, str(final_path))

                # Update metadata with final path
                vol_metadata.file_path = str(final_path)

                processed_files.append({
                    "filename": upload_file.filename,
                    "final_path": str(final_path),
                    "modality_info": detected_modality,
                    "metadata": vol_metadata,
                })

            except Exception as e:
                # Clean up temp file on error
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                raise HTTPException(
                    status_code=400,
                    detail=f"Error processing {upload_file.filename}: {str(e)}"
                )

        # Create database records
        # 1. Create or get patient
        patient, created = await metadata_service.get_or_create_patient(
            PatientCreate(patient_id=patient_id, patient_name=patient_name)
        )

        # 2. Create study
        study = await metadata_service.create_study(
            StudyCreate(
                patient_id=patient_id,
                study_date=datetime.now(),
                study_description=study_description or f"Upload {datetime.now().strftime('%Y-%m-%d')}",
            )
        )

        # 3. Create series and volumes
        created_volumes = []
        segmentation_volume_id = None

        # First pass: create segmentation if present
        for pf in processed_files:
            if pf["modality_info"]["modality"] == "SEG":
                series = await metadata_service.create_series(
                    SeriesCreate(
                        study_id=study.study_id,
                        modality="SEG",
                        modality_type=None,
                        series_description=(
                            segmentation_description or pf["modality_info"]["description"]
                        ),
                    )
                )

                vol_dict = metadata_to_volume_create_dict(
                    pf["metadata"],
                    series_id=series.series_id,
                    is_segmentation=True,
                )
                volume = await metadata_service.create_volume(
                    VolumeCreate(**vol_dict),
                    add_default_labels=True,
                )
                segmentation_volume_id = volume.volume_id
                created_volumes.append({
                    "volume_id": volume.volume_id,
                    "series_id": series.series_id,
                    "modality": "SEG",
                    "file_path": pf["final_path"],
                })

        # Second pass: create MR volumes linked to segmentation
        for pf in processed_files:
            if pf["modality_info"]["modality"] != "SEG":
                series = await metadata_service.create_series(
                    SeriesCreate(
                        study_id=study.study_id,
                        modality=pf["modality_info"]["modality"],
                        modality_type=pf["modality_info"]["modality_type"],
                        series_description=pf["modality_info"]["description"],
                    )
                )

                vol_dict = metadata_to_volume_create_dict(
                    pf["metadata"],
                    series_id=series.series_id,
                    is_segmentation=False,
                    segmentation_id=segmentation_volume_id,
                )
                volume = await metadata_service.create_volume(VolumeCreate(**vol_dict))
                created_volumes.append({
                    "volume_id": volume.volume_id,
                    "series_id": series.series_id,
                    "modality": pf["modality_info"]["modality"],
                    "modality_type": pf["modality_info"]["modality_type"],
                    "file_path": pf["final_path"],
                })

        return {
            "status": "success",
            "patient_id": patient_id,
            "patient_created": created,
            "study_id": study.study_id,
            "volumes": created_volumes,
            "has_segmentation": segmentation_volume_id is not None,
        }

    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Upload processing failed: {str(e)}"
        )


@router.post(
    "/upload/single",
    summary="Upload single NIfTI file",
    description="Upload a single NIfTI file to an existing study.",
)
async def upload_single_nifti(
    file: UploadFile = File(..., description="NIfTI file to upload"),
    study_id: str = Form(..., description="Existing study ID"),
    modality: str = Form("MR", description="Modality (MR, CT, SEG)"),
    modality_type: Optional[str] = Form(None, description="Modality type (t1n, t1c, t2w, t2f)"),
    series_description: Optional[str] = Form(None, description="Series description"),
    db: AsyncSession = Depends(get_db),
    volume_service: VolumeService = Depends(get_volume_service),
) -> dict:
    """
    Upload a single NIfTI file to an existing study.

    Useful for adding additional modalities or segmentations.

    Args:
        file: NIfTI file to upload.
        study_id: Existing study ID to add to.
        modality: DICOM modality (MR, CT, SEG).
        modality_type: Specific type (t1n, t1c, t2w, t2f).
        series_description: Optional description.
        db: Database session (injected).
        volume_service: Volume service (injected).

    Returns:
        Dictionary with created volume information.

    Raises:
        HTTPException 400: Invalid file format, or a modality / patient ID that
            cannot be used in a file name.
        HTTPException 404: Study not found.
    """
    metadata_service = MetadataService(db)

    # The modality (type) becomes part of the stored file name
    type_suffix = modality_type or modality.lower()
    _require_safe_identifier(type_suffix, "modality_type" if modality_type else "modality")

    # Validate file
    if not (file.filename.endswith(".nii") or file.filename.endswith(".nii.gz")):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file format: {file.filename}. Expected .nii or .nii.gz"
        )

    # Check study exists
    study = await metadata_service.get_study(study_id)
    if not study:
        raise HTTPException(status_code=404, detail=f"Study {study_id} not found")

    # Create patient directory (the ID comes from the database, which may hold
    # records created before identifiers were validated)
    _require_safe_identifier(study.patient_id, "patient_id")
    patient_dir = UPLOAD_DIR / study.patient_id
    final_path = patient_dir / f"{study.patient_id}-{type_suffix}.nii.gz"
    _require_inside(UPLOAD_DIR, patient_dir)
    _require_inside(patient_dir, final_path)
    patient_dir.mkdir(parents=True, exist_ok=True)

    # Save to temp and process
    with tempfile.NamedTemporaryFile(delete=False, suffix=".nii.gz") as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        # Extract metadata
        vol_metadata = volume_service.process_volume_file(tmp_path, compute_full_stats=True)

        # Move to permanent location
        shutil.move(tmp_path, str(final_path))
        vol_metadata.file_path = str(final_path)

        # Create series
        series = await metadata_service.create_series(
            SeriesCreate(
                study_id=study_id,
                modality=modality,
                modality_type=modality_type,
                series_description=series_description or f"{modality} {modality_type or ''}".strip(),
            )
        )

        # Create volume
        is_seg = modality == "SEG"
        vol_dict = metadata_to_volume_create_dict(
            vol_metadata,
            series_id=series.series_id,
            is_segmentation=is_seg,
        )
        volume = await metadata_service.create_volume(
            VolumeCreate(**vol_dict),
            add_default_labels=is_seg,
        )

        return {
            "status": "success",
            "study_id": study_id,
            "series_id": series.series_id,
            "volume_id": volume.volume_id,
            "file_path": str(final_path),
            "shape": [volume.shape_x, volume.shape_y, volume.shape_z],
        }

    except Exception as e:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")


# ==================== Delete Endpoints ====================

@router.delete(
    "/studies/{study_id}",
    summary="Delete study",
    description="Delete a study and all associated series, volumes, and files.",
)
async def delete_study(
    study_id: str,
    delete_files: bool = Query(True, description="Also delete volume files from disk"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Delete a study and associated data.

    Volume files are only removed if they are inside the upload directory. A
    record that points anywhere else (for example at a dataset file) loses its
    database entry but the file is left on disk.

    Args:
        study_id: Study identifier.
        delete_files: If True, also delete uploaded volume files from disk.
        db: Database session (injected).

    Returns:
        Status message.

    Raises:
        HTTPException 404: Study not found.
    """
    service = MetadataService(db)
    study = await service.get_study(study_id)

    if not study:
        raise HTTPException(status_code=404, detail=f"Study {study_id} not found")

    # Collect file paths before deletion
    file_paths = []
    if delete_files:
        for series in study.series_list:
            volumes = await service.get_volumes_for_series(series.series_id)
            for vol in volumes:
                file_paths.append(vol.file_path)

    # Delete from database
    deleted = await service.delete_study(study_id)

    if not deleted:
        raise HTTPException(status_code=500, detail="Failed to delete study")

    # Delete files from disk, but never outside the upload directory: the paths
    # come from database records, not from this request
    deleted_files = []
    for path in file_paths:
        if not _is_inside(UPLOAD_DIR, Path(path)):
            print(f"Warning: Not deleting {path}: outside the upload directory")
            continue
        try:
            if os.path.exists(path):
                os.unlink(path)
                deleted_files.append(path)
        except Exception as e:
            print(f"Warning: Failed to delete {path}: {e}")

    return {
        "status": "success",
        "study_id": study_id,
        "deleted_files": len(deleted_files),
    }


@router.delete(
    "/patients/{patient_id}",
    summary="Delete patient",
    description="Delete a patient and all associated studies, series, volumes, and files.",
)
async def delete_patient(
    patient_id: str,
    delete_files: bool = Query(True, description="Also delete volume files from disk"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Delete a patient and all associated data.

    Args:
        patient_id: Patient identifier.
        delete_files: If True, also delete volume files from disk.
        db: Database session (injected).

    Returns:
        Status message.

    Raises:
        HTTPException 400: delete_files is set and the patient ID cannot name a
            directory inside the upload directory.
        HTTPException 404: Patient not found.
    """
    # Check the directory to remove before anything is deleted
    patient_dir = UPLOAD_DIR / patient_id
    if delete_files:
        _require_safe_identifier(patient_id, "patient_id")
        _require_inside(UPLOAD_DIR, patient_dir)

    service = MetadataService(db)
    patient = await service.get_patient(patient_id)

    if not patient:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")

    # Delete from database (cascades to studies, series, volumes)
    deleted = await service.delete_patient(patient_id)

    if not deleted:
        raise HTTPException(status_code=500, detail="Failed to delete patient")

    # Delete patient directory if exists
    deleted_dir = False
    if delete_files and patient_dir.exists():
        try:
            shutil.rmtree(patient_dir)
            deleted_dir = True
        except Exception as e:
            print(f"Warning: Failed to delete {patient_dir}: {e}")

    return {
        "status": "success",
        "patient_id": patient_id,
        "directory_deleted": deleted_dir,
    }
