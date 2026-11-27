"""Populate the local PACS with the demonstration cases.

For each case ID in tools/demo_cases.txt (or --cases FILE) this script

1. only if --checkpoint is given: runs the trained model on cases that have no
   prediction yet, writing `predictions/masks/<case>_seg.nii.gz` (GPU machine),
2. converts the case to DICOM and uploads it to Orthanc: four MR series, the
   ground-truth mask and, if present, the model prediction as a separately labelled
   DICOM SEG series, and
3. registers the case with the custom React viewer (four MR volumes and the
   ground-truth mask) if the API is running and does not have it yet.

By default no model is run: cases are loaded with their ground truth and with whatever
prediction already exists under predictions/masks/. The BraTS scans must be under data/
(see the README); nothing is downloaded.

Usage (from the repo root, with the PACS running: `make start`):
    python tools/demo.py
    python tools/demo.py --checkpoint path/to/best_model.pth --device cuda
"""

from __future__ import annotations

import argparse
import contextlib
import gc
import os
import sys

import requests

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "api"))
sys.path.insert(0, os.path.join(REPO, "tools"))

from orthanc_client import OrthancClient  # noqa: E402
from push_to_pacs import DATA_DIRS, PREDICTION_DIR, push_case  # noqa: E402

DEFAULT_CASES = os.path.join(REPO, "tools", "demo_cases.txt")


def read_cases(path: str) -> list[str]:
    """Return the case IDs listed in a text file, ignoring blank lines and # comments."""
    with open(path, encoding="utf-8") as handle:
        lines = [line.strip() for line in handle]
    return [line for line in lines if line and not line.startswith("#")]


def case_files(case_id: str) -> dict[str, str] | None:
    """Return the subject dictionary the inference pipeline expects, or None if absent."""
    for root in DATA_DIRS:
        folder = os.path.join(root, case_id)
        if os.path.isdir(folder):
            subject = {"subject_id": case_id}
            for key, suffix in (("t1", "t1n"), ("t1c", "t1c"), ("t2w", "t2w"), ("t2f", "t2f")):
                subject[key] = os.path.join(folder, f"{case_id}-{suffix}.nii.gz")
            seg = os.path.join(folder, f"{case_id}-seg.nii.gz")
            if os.path.isfile(seg):
                subject["seg"] = seg
            return subject
    return None


def run_model(subjects: list[dict[str, str]], checkpoint: str, device_name: str) -> None:
    """Predict masks for the given subjects into predictions/masks/."""
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    # code/models.py and the api/models package share a name; the training code must
    # win here, so its folder goes first on the import path.
    sys.path.insert(0, os.path.join(REPO, "code"))
    import torch
    from inference import BraTSInference

    if device_name == "auto":
        if torch.cuda.is_available():
            device_name = "cuda"
        elif torch.backends.mps.is_available():
            device_name = "mps"
        else:
            device_name = "cpu"
    print(f"Running the model on {len(subjects)} case(s), device: {device_name}")
    output_dir = os.path.dirname(PREDICTION_DIR)
    pipeline = BraTSInference(checkpoint_path=checkpoint, device=torch.device(device_name))
    # One case per call, releasing cached GPU memory in between: on Apple MPS the cache
    # otherwise grows with every volume until the machine starts swapping.
    for subject in subjects:
        pipeline.predict_subjects(subjects=[subject], output_dir=output_dir)
        gc.collect()
        if device_name == "mps":
            torch.mps.empty_cache()
        elif device_name == "cuda":
            torch.cuda.empty_cache()


def register_with_viewer(subject: dict[str, str], api: str) -> str:
    """Upload a case to the custom viewer's API. Returns a short status string."""
    case_id = subject["subject_id"]
    try:
        known = requests.get(f"{api}/api/patients/{case_id}", timeout=10)
    except requests.RequestException:
        return "API not reachable, skipped"
    if known.status_code == 200:
        return "already registered"

    keys = ["t1", "t1c", "t2w", "t2f"] + (["seg"] if "seg" in subject else [])
    with contextlib.ExitStack() as stack:
        files = [("files", (os.path.basename(subject[k]),
                            stack.enter_context(open(subject[k], "rb")),
                            "application/gzip")) for k in keys]
        response = requests.post(
            f"{api}/api/upload",
            files=files,
            data={
                "patient_id": case_id,
                "study_description": "BraTS 2024 GLI demonstration case",
                "segmentation_description": "Ground truth (BraTS 2024 reference annotation)",
            },
            timeout=300,
        )
    return "registered" if response.ok else f"failed ({response.status_code})"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cases", default=DEFAULT_CASES, help="text file with one case ID per line")
    parser.add_argument("--checkpoint", help="trained model weights; without it no model is run")
    parser.add_argument("--device", default="auto", help="auto, cuda, mps or cpu")
    parser.add_argument("--orthanc", default="http://localhost:8042")
    parser.add_argument("--api", default="http://localhost:8000", help="custom viewer API")
    parser.add_argument("--no-push", action="store_true", help="only run the model")
    args = parser.parse_args()

    subjects = {}
    for case_id in read_cases(args.cases):
        subject = case_files(case_id)
        if subject is None:
            print(f"Skipping {case_id}: not found under data/")
            continue
        subjects[case_id] = subject
    if not subjects:
        sys.exit("None of the listed cases are under data/. See the README for the data layout.")

    missing = [s for case_id, s in subjects.items()
               if not os.path.isfile(os.path.join(PREDICTION_DIR, f"{case_id}_seg.nii.gz"))]
    if missing and args.checkpoint:
        if not os.path.isfile(args.checkpoint):
            sys.exit(f"Checkpoint not found: {args.checkpoint}")
        run_model(missing, args.checkpoint, args.device)
    elif missing:
        print(f"{len(missing)} case(s) have no prediction and will be loaded without one "
              "(no model is run unless --checkpoint is given).")

    if args.no_push:
        return
    orthanc = OrthancClient(args.orthanc)
    if not orthanc.health_check():
        sys.exit(f"Orthanc is not reachable at {args.orthanc}. Run 'make start' first.")
    for case_id, subject in subjects.items():
        with contextlib.redirect_stdout(open(os.devnull, "w", encoding="utf-8")):
            result = push_case(case_id, orthanc)
        viewer = register_with_viewer(subject, args.api)
        print(f"{case_id}: PACS ground truth {'yes' if result['has_segmentation'] else 'no'}, "
              f"model prediction {'yes' if result['has_prediction'] else 'no'}, "
              f"{result['upload']['errors']} upload errors; custom viewer: {viewer}")
    print(f"\nLoaded {len(subjects)} case(s).\n"
          "  Patient picker -> OHIF  http://localhost:8000/static/index.html\n"
          "  OHIF study list         http://localhost:8042/ohif/\n"
          "  Custom viewer           http://localhost:5173")


if __name__ == "__main__":
    main()
