# Project Assistant Rules
You are the coding assistant for this repository. Follow the rules below when modifying or creating files.

## Project Purpose
This repository implements a full training + inference pipeline for MRI tumor segmentation (Swin-UNETR). The downstream goal is to deploy an OHIF–PACS system, with DICOM support for the tumor segmentation masks, and expose this via a small FastAPI service suitable for local and cloud (GCP) deployment.
All refactoring must **preserve model outputs, training behavior, and inference logic**.

---

## Repository Structure (concise)
1. `code/models.py` (Model factory + summary + inference loader)
2. `code/train.py` (Launcher / hardware-aware presets / main entrypoint)
3. `code/training.py` (Engine / epoch + validation loops)
4. `code/data_handling.py` (Data indexing, transforms, and loaders)
5. `code/inference.py` (Prediction on new scans)
6. `code/losses.py`
7. `code/metrics.py`
8. `code/logging_utils.py` (Logging, checkpointing, early stopping)
9. `code/run.sh` (Shell script wrapper)
10. `DEPLOYMENT.md`/other docs (high-level plans)
11. `pacs-bridge/` (PACS bridge + DICOM integration)
12. `pacs-bridge/docker-compose.yml` 
13. `pacs-bridge/orthanc.json`
14. `api/` (to be created: FastAPI deployment wrapper)

## Strict Rules (Do Not Break)
- **Do not change any algorithmic behavior.**
- **Do not modify default hyperparameters unless explicitly instructed.**
- **Do not rename public functions or classes.**
- **Do not change input/output tensor shapes.**
- **Do not remove comments that document reasoning.**

If unsure: **ask before refactoring.** 

## Refactoring Expectations:
When editing code:
- Add PEP 585 type hints to all functions.
- Add Google-style docstrings to every class and function.
- Ensure variable names and flow remain recognizable (no “clever rewrites”).

## Code Style
- Prefer clear, boring code over clever abstractions.
- Max line length: **100**
- Use `typing` types (`dict[str, Any]`, not `Dict` from old style).
- Use snake_case for variables and functions, PascalCase for classes.

## PACS Bridge & DICOM/OHIF Integration
You must help build a minimal but robust **PACS bridge** so that BraTS-style NIfTI inputs and model segmentations can be visualized as overlays in OHIF via Orthanc.

### High-Level Goal

Connect the existing 3D BraTS inference pipeline to an **Orthanc + OHIF** stack so that:
- Input: per-subject 4 MR modalities in NIfTI (`t1`, `t1c`, `t2w`, `t2f`).
- Model: unchanged Swin-UNETR inference, outputs `<subject_id>_seg.nii.gz`.
- Output: 4 DICOM MR series + 1 DICOM SEG per subject stored in Orthanc.
- Viewer: OHIF (via DICOMweb) can:
  - List MR series (T1, T1c, T2, FLAIR).
  - Toggle segmentation overlay (ET, SNFH, NETC, RC) per subject - show the full tumor, but ability to hover and specify regions. 

Do **not** change training/inference algorithms; build adapters around them.

### Geometry & Metadata Requirements (Critical)

For overlays to align in OHIF (this may or may not be correct):
- Use NIfTI affine to set:
  - `PixelSpacing`, `SliceThickness`, `ImageOrientationPatient`, `ImagePositionPatient`.
- Ensure:
  - One `StudyInstanceUID` per subject.
  - One `FrameOfReferenceUID` shared by all MR series + SEG for that subject.
  - Distinct `SeriesInstanceUID` per MR modality and per SEG.
- Segment metadata:
  - Names: `ET`, `SNFH`, `NETC`, `RC`.
  - Colors: red, yellow, green, blue.

### Orthanc + OHIF Expectations (this may or may not be correct)
- Orthanc exposes DICOM (C-STORE) and DICOMweb.
- OHIF is pointed at Orthanc’s DICOMweb root.
- Segmentation extension is enabled (OHIF v3+).

After running bridge + push:

- Orthanc shows one study per subject, with 4 MR series + 1 SEG.
- In OHIF:
  - The 4 MR series appear with readable descriptions (T1/T1c/T2/FLAIR).
  - The SEG object appears and can be toggled; each segment is individually visible.

- Extend (but don’t break) `code/inference.py`: I want it to include metrics for per region scores (ET, WT, TC, and RC values Dice, and HD95 etc.)

## Workflow When Asking Claude
**Always do this before writing code:**
1. Generate a **plan** (do not write code yet).
2. Review plan.
3. After approval → apply changes.