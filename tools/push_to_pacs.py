"""Convert one BraTS case to DICOM (4 MR series + DICOM SEG) and upload it to Orthanc.

Uses the API's own converter and Orthanc client. CPU only; no model is run.

Usage (from the repo root, with the PACS running):
    python tools/push_to_pacs.py BraTS-GLI-00528-101
    python tools/push_to_pacs.py BraTS-GLI-02073-100 --mask path/to/predicted_seg.nii.gz

The case's ground-truth `<case>-seg.nii.gz` is converted when the case has one. A model
prediction is added as a second, separately labelled DICOM SEG series when --mask is
given, or when `predictions/masks/<case>_seg.nii.gz` exists. The mask must be on the voxel grid
of the scan (masks written by code/inference.py are).

Any study already in Orthanc for the case is replaced.
"""

from __future__ import annotations

import argparse
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "api"))

from dicom_converter import convert_patient_to_dicom  # noqa: E402
from orthanc_client import OrthancClient  # noqa: E402

DATA_DIRS = [
    os.path.join(REPO, "data", "training_data1_v2"),
    os.path.join(REPO, "data", "training_data_additional"),
    os.path.join(REPO, "data", "validation_data"),
]
CACHE_DIR = os.path.join(REPO, "dicom_cache")
PREDICTION_DIR = os.path.join(REPO, "predictions", "masks")


def push_case(case_id: str, orthanc: OrthancClient, mask: str | None = None) -> dict:
    """Convert a case, replace its study in Orthanc and return the conversion result.

    Args:
        case_id: Case folder name, e.g. "BraTS-GLI-00528-101".
        orthanc: Client for the running Orthanc server.
        mask: Predicted mask to add; defaults to `predictions/masks/<case>_seg.nii.gz`
            if present.

    Returns:
        The converter's result dictionary plus the upload statistics under "upload".
    """
    if mask is None:
        default_mask = os.path.join(PREDICTION_DIR, f"{case_id}_seg.nii.gz")
        mask = default_mask if os.path.isfile(default_mask) else None

    result = convert_patient_to_dicom(case_id, DATA_DIRS, CACHE_DIR, prediction_path=mask)
    # Orthanc keeps the first copy of an instance it already has, so replace the study.
    if orthanc.study_exists(result["study_uid"]):
        orthanc.delete_study(result["study_uid"])
    result["upload"] = orthanc.upload_dicom_directory(result["dicom_dir"])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("case_id", help="e.g. BraTS-GLI-00528-101")
    parser.add_argument("--mask", help="predicted mask (.nii.gz) to add as a model prediction")
    parser.add_argument("--orthanc", default="http://localhost:8042")
    args = parser.parse_args()

    orthanc = OrthancClient(args.orthanc)
    if not orthanc.health_check():
        sys.exit(f"Orthanc is not reachable at {args.orthanc}. Run 'make start' first.")
    if not any(os.path.isdir(os.path.join(root, args.case_id)) for root in DATA_DIRS):
        sys.exit(f"Case {args.case_id} not found under data/ ({', '.join(DATA_DIRS)})")
    if args.mask and not os.path.isfile(args.mask):
        sys.exit(f"Mask not found: {args.mask}")

    result = push_case(args.case_id, orthanc, args.mask)
    upload = result["upload"]
    print(f"\nUploaded {upload['uploaded']} files ({upload['errors']} errors); "
          f"ground truth: {'yes' if result['has_segmentation'] else 'no'}, "
          f"model prediction: {'yes' if result['has_prediction'] else 'no'}")
    print(f"Open: {args.orthanc}/ohif/viewer?StudyInstanceUIDs={result['study_uid']}")


if __name__ == "__main__":
    main()
