"""Convert one BraTS case to DICOM (4 MR series + DICOM SEG) and upload it to Orthanc.

Uses the API's own converter and Orthanc client. CPU only; no model is run.

Usage (from the repo root, with the PACS running):
    .venv/bin/python tools/push_to_pacs.py BraTS-GLI-00528-101
    .venv/bin/python tools/push_to_pacs.py BraTS-GLI-02073-100 \
        --mask code/inference/data_aug3_inference_outputs/masks/BraTS-GLI-02073-100_seg.nii.gz

Without --mask the case's ground-truth `<case>-seg.nii.gz` is used (if present).
Re-uploading is safe: instance UIDs are deterministic. Orthanc keeps the first copy of an
instance, so to replace a case's mask, delete the study in Orthanc first.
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
MODALITIES = ["t1n", "t1c", "t2w", "t2f"]


def find_case(case_id: str) -> str:
    """Return the folder holding the case's NIfTI files."""
    for root in DATA_DIRS:
        path = os.path.join(root, case_id)
        if os.path.isdir(path):
            return path
    sys.exit(f"Case {case_id} not found under data/ ({', '.join(DATA_DIRS)})")


def stage_with_mask(case_id: str, case_dir: str, mask: str) -> str:
    """Create dicom_cache/_staging/<case>/ with symlinks to the MR files and the given mask.

    The converter expects `<case>-seg.nii.gz` next to the MR files; symlinks avoid
    writing anything into data/.
    """
    stage = os.path.join(REPO, "dicom_cache", "_staging", case_id)
    os.makedirs(stage, exist_ok=True)
    links = {f"{case_id}-{m}.nii.gz": os.path.join(case_dir, f"{case_id}-{m}.nii.gz")
             for m in MODALITIES}
    links[f"{case_id}-seg.nii.gz"] = os.path.abspath(mask)
    for name, target in links.items():
        link = os.path.join(stage, name)
        if os.path.islink(link):
            os.unlink(link)  # only ever replaces a symlink this script created
        os.symlink(target, link)
    return os.path.dirname(stage)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("case_id", help="e.g. BraTS-GLI-00528-101")
    parser.add_argument("--mask", help="predicted mask (.nii.gz) to use instead of ground truth")
    parser.add_argument("--orthanc", default="http://localhost:8042")
    args = parser.parse_args()

    orthanc = OrthancClient(args.orthanc)
    if not orthanc.health_check():
        sys.exit(f"Orthanc is not reachable at {args.orthanc}. Run 'make start' first.")

    case_dir = find_case(args.case_id)
    if args.mask:
        if not os.path.isfile(args.mask):
            sys.exit(f"Mask not found: {args.mask}")
        search_dirs = [stage_with_mask(args.case_id, case_dir, args.mask)]
        out_dir = os.path.join(REPO, "dicom_cache", "with_mask")
    else:
        search_dirs = [os.path.dirname(case_dir)]
        out_dir = os.path.join(REPO, "dicom_cache")

    result = convert_patient_to_dicom(args.case_id, search_dirs, out_dir)
    upload = orthanc.upload_dicom_directory(result["dicom_dir"])
    print(f"\nUploaded {upload['uploaded']} files ({upload['errors']} errors); "
          f"segmentation: {'yes' if result['has_segmentation'] else 'no'}")
    print(f"Open: {args.orthanc}/ohif/viewer?StudyInstanceUIDs={result['study_uid']}")


if __name__ == "__main__":
    main()
