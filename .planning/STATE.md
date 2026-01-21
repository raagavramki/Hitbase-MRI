# GSD State

## Project Reference

See: .planning/PROJECT.md (updated 2026-01-20)

**Core value:** Radiologists can view MRI scans with tumor segmentation overlays in a responsive, controllable interface
**Current focus:** Milestone v1.0 — Custom Viewer

## Current Position

Phase: Not started (defining requirements)
Plan: —
Status: Defining requirements
Last activity: 2026-01-20 — Milestone v1.0 started

## Accumulated Context

### Key Decisions
- Replacing OHIF + Orthanc entirely (not extending)
- WebGL client-side rendering
- SQLite for v1 metadata storage
- Preserve existing DICOM UIDs

### Technical Notes
- Existing DICOM converter has geometry logic in `api/dicom_converter.py`
- BraTS labels: ET (red), SNFH (yellow), NETC (green), RC (blue)
- Must not modify training/inference behavior

### Blockers
(None)

---
*State initialized: 2026-01-20*
