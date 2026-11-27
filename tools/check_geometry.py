"""Check that converted DICOM and saved predictions sit where the NIfTI affine says.

The check uses synthetic volumes (no patient data) stored in several voxel orientations,
runs them through the project's own code and compares positions voxel by voxel:

1. DICOM MR: every pixel lies at the patient position (LPS) given by the NIfTI affine
   and carries the value of that voxel; slices use the standard axial layout.
2. DICOM SEG: every marked pixel lies at the position of a voxel of that class in the
   NIfTI mask, and no labelled voxel is missing.
3. Inference: a prediction in the RAS voxel order used by the model is written back in
   the voxel order of the reference scan (skipped when torch/MONAI are not installed).

Usage (from the repo root):
    python tools/check_geometry.py
    python tools/check_geometry.py --case-dir data/training_data1_v2/<case id>

With --case-dir, checks 1 and 2 are repeated on a real case; nothing is written outside
a temporary directory.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import sys
import tempfile

import nibabel as nib
import numpy as np
import pydicom

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "api"))
sys.path.insert(0, os.path.join(REPO, "code"))

from dicom_converter import convert_patient_to_dicom  # noqa: E402

MODALITIES = ["t1n", "t1c", "t2w", "t2f"]
LABEL_BY_NAME = {"NETC": 1, "SNFH": 2, "ET": 3, "RC": 4}
ORIENTATIONS = ["RAS", "LAS", "LPS", "PSR", "ILA"]
TOLERANCE_MM = 1e-3


def synthetic_case(folder: str, case_id: str, axcodes: str, oblique: bool) -> None:
    """Write four random MR volumes and a random label map in the given voxel order."""
    rng = np.random.default_rng(sum(map(ord, axcodes)) + int(oblique))
    shape = (11, 14, 9)
    affine = np.diag([1.0, 1.2, 1.5, 1.0])  # anisotropic, so axis swaps cannot hide
    affine[:3, 3] = [-37.0, 21.5, -8.0]
    if oblique:
        angle = np.deg2rad(8.0)
        rotation = np.array([[np.cos(angle), -np.sin(angle), 0.0],
                             [np.sin(angle), np.cos(angle), 0.0],
                             [0.0, 0.0, 1.0]])
        affine[:3, :3] = rotation @ affine[:3, :3]
    target = nib.orientations.axcodes2ornt(tuple(axcodes))
    change = nib.orientations.ornt_transform(nib.orientations.io_orientation(affine), target)

    os.makedirs(folder, exist_ok=True)
    volumes = {m: rng.integers(0, 3000, size=shape).astype(np.float32) for m in MODALITIES}
    volumes["seg"] = rng.integers(0, 5, size=shape).astype(np.uint8)
    for name, data in volumes.items():
        image = nib.Nifti1Image(data, affine).as_reoriented(change)
        nib.save(image, os.path.join(folder, f"{case_id}-{name}.nii.gz"))


def nifti_positions(path: str) -> tuple[np.ndarray, np.ndarray]:
    """Return the LPS position (N, 3) and value (N,) of every voxel of a NIfTI file."""
    image = nib.load(path)
    data = np.asanyarray(image.dataobj)
    index = np.indices(data.shape).reshape(3, -1)
    # Plain matrix product; the errstate guard silences spurious floating-point
    # warnings that some BLAS builds raise for it, and the result is checked instead.
    with np.errstate(all="ignore"):
        ras = image.affine @ np.vstack([index, np.ones(index.shape[1])])
    if not np.isfinite(ras).all():
        raise FloatingPointError(f"non-finite voxel positions for {path}")
    lps = ras[:3] * np.array([[-1.0], [-1.0], [1.0]])
    return lps.T, data.reshape(-1)


def pixel_positions(position, orientation, spacing, rows: int, columns: int) -> np.ndarray:
    """Return the LPS position (rows, columns, 3) of each pixel of one DICOM frame."""
    position = np.asarray(position, dtype=float)
    row_cosine = np.asarray(orientation[:3], dtype=float)
    col_cosine = np.asarray(orientation[3:], dtype=float)
    r, c = np.meshgrid(np.arange(rows), np.arange(columns), indexing="ij")
    return (position
            + c[..., None] * float(spacing[1]) * row_cosine
            + r[..., None] * float(spacing[0]) * col_cosine)


def sort_by_position(positions: np.ndarray, values: np.ndarray):
    """Order points by position so two descriptions of the same grid can be compared."""
    keys = np.round(positions / TOLERANCE_MM).astype(np.int64)
    order = np.lexsort((keys[:, 2], keys[:, 1], keys[:, 0]))
    return positions[order], values[order]


def check_mr_series(dicom_dir: str, series_number: int, nifti_path: str) -> list[str]:
    """Compare one converted MR series with its NIfTI source. Returns failures."""
    failures = []
    files = sorted(f for f in os.listdir(dicom_dir) if f.startswith(f"series_{series_number}_"))
    slices = [pydicom.dcmread(os.path.join(dicom_dir, f)) for f in files]
    slices.sort(key=lambda ds: int(ds.InstanceNumber))

    positions, values = [], []
    for ds in slices:
        grid = pixel_positions(ds.ImagePositionPatient, ds.ImageOrientationPatient,
                               ds.PixelSpacing, ds.Rows, ds.Columns)
        positions.append(grid.reshape(-1, 3))
        values.append(ds.pixel_array.reshape(-1))
    dcm_pos, dcm_val = sort_by_position(np.vstack(positions), np.concatenate(values))

    nii_pos, nii_val = nifti_positions(nifti_path)
    lo, hi = float(nii_val.min()), float(nii_val.max())
    expected = ((nii_val.astype(np.float64) - lo) / (hi - lo) * 4095).astype(np.uint16)
    nii_pos, expected = sort_by_position(nii_pos, expected)

    if dcm_pos.shape != nii_pos.shape:
        return [f"voxel count differs: DICOM {dcm_pos.shape[0]}, NIfTI {nii_pos.shape[0]}"]
    worst = float(np.abs(dcm_pos - nii_pos).max())
    if worst > 10 * TOLERANCE_MM:
        failures.append(f"positions differ by up to {worst:.4f} mm")
    if not np.array_equal(dcm_val, expected):
        failures.append(f"{int((dcm_val != expected).sum())} pixel values differ")

    # Standard axial layout: columns toward Left (+x), rows toward Posterior (+y),
    # slices stacked toward Superior (+z), right-handed.
    row = np.asarray(slices[0].ImageOrientationPatient[:3], dtype=float)
    col = np.asarray(slices[0].ImageOrientationPatient[3:], dtype=float)
    step = (np.asarray(slices[-1].ImagePositionPatient, dtype=float)
            - np.asarray(slices[0].ImagePositionPatient, dtype=float))
    if not (row[0] > 0.9 and col[1] > 0.9 and step[2] > 0 and np.cross(row, col) @ step > 0):
        failures.append(f"not a standard axial layout: row {row}, column {col}, step {step}")
    return failures


def check_seg(seg_path: str, nifti_path: str) -> list[str]:
    """Compare one DICOM SEG object with its NIfTI label map. Returns failures."""
    ds = pydicom.dcmread(seg_path)
    shared = ds.SharedFunctionalGroupsSequence[0]
    orientation = shared.PlaneOrientationSequence[0].ImageOrientationPatient
    spacing = shared.PixelMeasuresSequence[0].PixelSpacing
    label_of = {int(s.SegmentNumber): LABEL_BY_NAME[s.SegmentLabel.split(" ")[0]]
                for s in ds.SegmentSequence}

    frames = ds.pixel_array
    if frames.ndim == 2:
        frames = frames[None]
    positions, values = [], []
    for frame, group in zip(frames, ds.PerFrameFunctionalGroupsSequence):
        number = int(group.SegmentIdentificationSequence[0].ReferencedSegmentNumber)
        grid = pixel_positions(group.PlanePositionSequence[0].ImagePositionPatient,
                               orientation, spacing, ds.Rows, ds.Columns)
        marked = frame.astype(bool)
        positions.append(grid[marked])
        values.append(np.full(int(marked.sum()), label_of[number]))
    seg_pos, seg_val = sort_by_position(np.vstack(positions), np.concatenate(values))

    nii_pos, nii_val = nifti_positions(nifti_path)
    labelled = nii_val > 0
    nii_pos, nii_val = sort_by_position(nii_pos[labelled], nii_val[labelled])

    if seg_pos.shape != nii_pos.shape:
        return [f"labelled voxels differ: SEG {seg_pos.shape[0]}, NIfTI {nii_pos.shape[0]}"]
    failures = []
    worst = float(np.abs(seg_pos - nii_pos).max())
    if worst > 10 * TOLERANCE_MM:
        failures.append(f"positions differ by up to {worst:.4f} mm")
    if not np.array_equal(seg_val, nii_val.astype(seg_val.dtype)):
        failures.append("class labels differ at matching positions")
    return failures


def check_case(case_dir: str, case_id: str, work_dir: str, prediction: bool) -> list[str]:
    """Convert one case and run the MR and SEG checks. Returns failures."""
    seg_nifti = os.path.join(case_dir, f"{case_id}-seg.nii.gz")
    with contextlib.redirect_stdout(io.StringIO()):  # the converter prints its progress
        result = convert_patient_to_dicom(
            case_id, [os.path.dirname(case_dir)], work_dir,
            prediction_path=seg_nifti if prediction else None,
        )
    failures = []
    for number, modality in enumerate(MODALITIES, start=1):
        path = os.path.join(case_dir, f"{case_id}-{modality}.nii.gz")
        failures += [f"{modality}: {f}" for f in
                     check_mr_series(result["dicom_dir"], number, path)]
    if not os.path.isfile(seg_nifti):
        print("  (no ground-truth mask in this case: MR series checked only)")
        return failures
    sources = ["ground_truth"] + (["prediction"] if prediction else [])
    for source in sources:
        seg_path = os.path.join(result["dicom_dir"], f"segmentation_{source}.dcm")
        if not os.path.isfile(seg_path):
            failures.append(f"{source}: SEG object was not written")
            continue
        failures += [f"{source}: {f}" for f in check_seg(seg_path, seg_nifti)]
    if prediction:
        labels = {}
        for source in sources:
            ds = pydicom.dcmread(os.path.join(result["dicom_dir"],
                                              f"segmentation_{source}.dcm"))
            labels[source] = (ds.SeriesDescription, ds.SegmentSequence[0].SegmentLabel,
                              ds.SegmentSequence[0].SegmentAlgorithmType)
        if any(a == b for a, b in zip(labels["ground_truth"], labels["prediction"])):
            failures.append(f"ground truth and prediction are not distinguishable: {labels}")
    return failures


def check_inference_round_trip() -> list[str] | None:
    """Check that predictions are saved in the reference voxel order. None if skipped."""
    try:
        from monai.transforms import EnsureChannelFirst, LoadImage, Orientation
        from inference import reorient_to_reference
    except ImportError as error:
        print(f"  skipped (training packages not installed: {error.name})")
        return None

    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        for axcodes in ORIENTATIONS:
            synthetic_case(tmp, "case", axcodes, oblique=False)
            reference = os.path.join(tmp, "case-seg.nii.gz")
            stored = np.asanyarray(nib.load(reference).dataobj)
            # What the model pipeline sees: the label map in RAS voxel order.
            as_ras = Orientation(axcodes="RAS", labels=None)(
                EnsureChannelFirst()(LoadImage(image_only=True)(reference)))
            restored = reorient_to_reference(np.asarray(as_ras[0]), nib.load(reference))
            if not np.array_equal(restored, stored):
                failures.append(f"{axcodes}: prediction is not restored to the stored order")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case-dir", help="also check a real case folder (read only)")
    args = parser.parse_args()

    failed = False
    print("DICOM MR and SEG positions, synthetic volumes")
    with tempfile.TemporaryDirectory() as tmp:
        for axcodes in ORIENTATIONS:
            for oblique in (False, True):
                name = f"SYN-{axcodes}{'-oblique' if oblique else ''}"
                synthetic_case(os.path.join(tmp, "nifti", name), name, axcodes, oblique)
                failures = check_case(os.path.join(tmp, "nifti", name), name,
                                      os.path.join(tmp, "dicom"), prediction=True)
                print(f"  {name:<16} {'ok' if not failures else 'FAILED: ' + '; '.join(failures)}")
                failed |= bool(failures)

    print("Prediction written back in the reference voxel order")
    failures = check_inference_round_trip()
    if failures is not None:
        print(f"  {'ok' if not failures else 'FAILED: ' + '; '.join(failures)}")
        failed |= bool(failures)

    if args.case_dir:
        case_dir = os.path.abspath(args.case_dir.rstrip("/"))
        case_id = os.path.basename(case_dir)
        print(f"DICOM MR and SEG positions, {case_id}")
        with tempfile.TemporaryDirectory() as tmp:
            failures = check_case(case_dir, case_id, tmp, prediction=False)
        print(f"  {'ok' if not failures else 'FAILED: ' + '; '.join(failures)}")
        failed |= bool(failures)

    print("FAILED" if failed else "All geometry checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
