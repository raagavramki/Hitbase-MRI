# Hitbase MRI

## What This Is

A medical imaging platform for MRI brain tumor segmentation. Provides a complete pipeline from training (Swin-UNETR on BraTS data) through inference, with a custom viewer for clinical review of scans and AI-generated segmentations.

## Core Value

Radiologists can view MRI scans with tumor segmentation overlays in a responsive, controllable interface — without dependency on external PACS/viewer platforms.

## Requirements

### Validated

<!-- Shipped and confirmed valuable. -->

- ✓ Swin-UNETR training pipeline with hardware-aware configuration — v0
- ✓ BraTS data handling with MONAI transforms — v0
- ✓ Inference pipeline with sliding window and post-processing — v0
- ✓ Per-region metrics (Dice, HD95) for ET, WT, TC, RC — v0
- ✓ GCP/Vertex AI integration for cloud training — v0
- ✓ NIfTI to DICOM conversion with geometry preservation — v0

### Active

<!-- Current scope. Building toward these. -->

- [ ] Custom backend API for study/series/instance management
- [ ] Support for NIfTI and DICOM file uploads
- [ ] Stable UID system (preserve DICOM UIDs, generate for NIfTI)
- [ ] Database-backed metadata storage with filesystem volumes
- [ ] React-based viewer with WebGL rendering
- [ ] 2D slice viewing (axial, sagittal, coronal)
- [ ] Window/level controls for brightness/contrast
- [ ] Segmentation overlay with per-region toggles (ET, SNFH, NETC, RC)
- [ ] Study browser interface

### Out of Scope

<!-- Explicit boundaries. Includes reasoning to prevent re-adding. -->

- 3D volume rendering — complexity, not needed for v1 clinical review
- MPR (multiplanar reconstruction) — defer to v2
- Multi-user auth and audit trail — single user sufficient for v1
- Real-time collaboration — not a v1 requirement
- OHIF/Orthanc integration — being replaced, not extended
- Mobile support — desktop browser focus for v1

## Context

**Existing infrastructure:**
- Training/inference pipeline is stable and should not be modified
- PACS bridge code exists in `pacs-bridge/` and `api/` — will be replaced, not extended
- DICOM converter in `api/dicom_converter.py` has geometry logic that may be reusable

**Technical environment:**
- Python backend (FastAPI existing pattern)
- React frontend (new)
- WebGL for volume rendering in browser
- SQLite or Postgres for metadata
- Filesystem storage for volume data

**BraTS segmentation labels:**
- ET (Enhancing Tumor) — red
- SNFH (Surrounding Non-enhancing FLAIR Hyperintensity) — yellow
- NETC (Non-Enhancing Tumor Core) — green
- RC (Resection Cavity) — blue

## Constraints

- **Training/inference untouched**: Do not modify model behavior, hyperparameters, or tensor shapes
- **UID stability**: StudyInstanceUID, SeriesInstanceUID, SOPInstanceUID must be deterministic and persistent
- **Browser rendering**: Volume rendering happens client-side (WebGL), not server-streamed
- **Code style**: PEP 585 type hints, Google-style docstrings, max 100 char lines

## Current Milestone: v1.0 Custom Viewer

**Goal:** Replace OHIF + Orthanc with custom viewer stack for clinical MRI review

**Target features:**
- Backend API for study management (list, upload, fetch volumes)
- React viewer with 2D slice navigation
- Window/level adjustment
- Segmentation overlay with per-region control

## Key Decisions

<!-- Decisions that constrain future work. Add throughout project lifecycle. -->

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Replace OHIF+Orthanc (not extend) | Full control over stack, avoid platform dependencies | — Pending |
| WebGL client-side rendering | Responsive interaction, no server streaming overhead | — Pending |
| SQLite for v1 metadata | Simple, no infrastructure, sufficient for single-user | — Pending |
| Preserve DICOM UIDs when present | Maintain compatibility with existing DICOM workflows | — Pending |

---
*Last updated: 2026-01-20 after milestone v1.0 initialization*
