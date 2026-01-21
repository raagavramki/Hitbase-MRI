# Feature Landscape: Medical Imaging Viewer for Clinical Review

**Domain:** Medical imaging viewer for MRI brain tumor review with AI segmentation overlays
**Researched:** 2026-01-20
**Overall Confidence:** MEDIUM (based on domain knowledge, WebSearch unavailable for verification)

## Executive Summary

Medical imaging viewers for clinical review have a well-established feature set developed over decades of radiology practice. This document categorizes features into table stakes (must-have for any clinical-grade viewer), differentiators (competitive advantages), and anti-features (things to explicitly NOT build for v1).

For the Hitbase MRI viewer scope (brain MRI with tumor segmentation), the critical table stakes are: reliable 2D slice navigation, accurate window/level adjustment, responsive segmentation overlay controls, and a functional study browser. The v1 scope defined in PROJECT.md aligns well with clinical requirements.

---

## Table Stakes

Features users expect. Missing any of these makes the product feel incomplete or unusable for clinical review.

### Core Viewing

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **2D Slice Navigation** | Radiologists review volumes slice-by-slice; primary interaction mode | Medium | Must support scroll wheel, arrow keys, and slider. Fast response (<50ms) critical. |
| **Multi-planar Views (Axial/Sagittal/Coronal)** | Standard anatomical orientations for brain imaging | Medium | Not full MPR reconstruction - just reoriented slices from volume data |
| **Window/Level (Brightness/Contrast)** | Every scan requires W/L adjustment for optimal tissue visualization | Low | Presets for brain (W:80/L:40), bone, soft tissue. Mouse drag interaction standard. |
| **Zoom and Pan** | Examine regions of interest at detail | Low | Mouse wheel zoom, drag to pan. Must preserve image quality at zoom. |
| **Series Selection** | MRI studies have multiple sequences (T1, T1c, T2, FLAIR) | Low | List all available series, click to display |
| **Slice Position Indicator** | Know where you are in the volume | Low | Slice number, total slices, anatomical position indicator |

### Segmentation Overlay

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Segmentation Toggle (on/off)** | Must be able to view underlying anatomy without overlay | Low | Global toggle for all segmentation |
| **Per-Region Toggles** | Different tumor regions (ET, SNFH, NETC, RC) have clinical significance | Medium | Individual checkboxes/buttons per segment |
| **Opacity Control** | Balance between seeing segmentation and underlying tissue | Low | Single slider, 0-100% |
| **Color Legend** | Know what each color represents | Low | Display: ET=red, SNFH=yellow, NETC=green, RC=blue |
| **Overlay Alignment** | Segmentation must align with underlying MRI | High | Critical for clinical trust. Geometry from NIfTI affine must match. |

### Study Management

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Study Browser/List** | Navigate between patients/studies | Medium | List with patient ID, date, description. Search/filter. |
| **Series Thumbnails** | Quick visual identification of series | Low | Small preview images in series selector |
| **Loading Indicator** | Studies take time to load; user needs feedback | Low | Progress bar or spinner during load |

### Display Quality

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Correct Orientation Labels** | R/L/A/P/S/I markers on viewport | Low | Based on image orientation from DICOM/NIfTI header |
| **Measurement Display (Voxel Info)** | Hover to see pixel value, coordinates | Low | Show intensity value and position under cursor |
| **Interpolation Quality** | Smooth display at different zoom levels | Low | Bilinear interpolation minimum; bicubic preferred |

---

## Differentiators

Features that set the product apart from generic viewers. Not expected by default, but valued when present.

### AI Integration

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **On-Demand Inference** | Run AI segmentation on new scans without pre-processing | High | Requires backend inference endpoint. Defer to v2. |
| **Confidence Visualization** | Show AI prediction certainty per-voxel | High | Requires model output probability maps. Defer to v2. |
| **Metrics Display** | Show Dice, HD95 per region when ground truth available | Medium | Already computed in inference pipeline. Good v1 candidate. |
| **Comparison View (AI vs Manual)** | Side-by-side with expert segmentation | Medium | Useful for validation studies. Defer to v2. |

### Workflow Enhancement

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Keyboard Shortcuts** | Power users navigate faster with keys | Low | W/L reset, next/prev series, toggle overlay. Good v1 add. |
| **Viewport Presets** | One-click layouts (1x1, 2x2, etc.) | Medium | Single viewport sufficient for v1. Defer multi-viewport. |
| **Hanging Protocols** | Auto-arrange series by type (T1 left, T2 right) | High | Complex DICOM tag logic. Defer to v2+. |
| **Quick Scrolling Sync** | Scroll through all series at same anatomical position | Medium | Requires cross-series spatial registration. Defer to v2. |

### Clinical Documentation

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Annotations (Text/Arrow)** | Mark findings for communication | Medium | Persistent storage required. Defer to v2. |
| **Measurement Tools (Ruler/Area)** | Quantify lesion size | Medium | Common in radiology but not critical for AI review workflow. Defer. |
| **Report Generation** | Export findings as structured report | High | Requires integration with reporting systems. Defer. |
| **Screenshot/Export** | Save current view as image | Low | Good v1 candidate. Simple canvas export. |

### Performance

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Progressive Loading** | Show low-res immediately, enhance | Medium | Better UX for large studies. Consider for v1 if time. |
| **Prefetching** | Load adjacent slices ahead of scroll | Low | Significant UX improvement. Good v1 candidate. |
| **WebGL Rendering** | GPU-accelerated display | Medium | Already in v1 scope. Required for smooth interaction. |

---

## Anti-Features

Features to explicitly NOT build for v1. Common mistakes in this domain.

| Anti-Feature | Why Avoid | What to Do Instead |
|--------------|-----------|-------------------|
| **3D Volume Rendering** | High complexity, rarely used for brain MRI review, performance intensive | Stick with 2D slice viewing. Can add in v2 if validated need. |
| **Full MPR Reconstruction** | Complex geometry math, easy to get wrong, 2D slices sufficient | Pre-oriented slices (axial/sagittal/coronal) from volume resampling |
| **Multi-User Authentication** | Adds complexity, security burden, not needed for v1 use case | Single-user local deployment. Add auth when multi-user required. |
| **DICOM Networking (C-STORE/C-FIND)** | Complex protocol, requires PACS integration expertise | REST API for uploads, not DICOM protocol. Can add bridge later. |
| **Integration with Hospital RIS/PACS** | Massive scope creep, requires HL7/FHIR expertise | Standalone viewer. Integration is a separate milestone. |
| **Mobile/Tablet Support** | Different interaction paradigm, requires responsive redesign | Desktop browser focus. Mobile is separate product decision. |
| **Real-Time Collaboration** | Complex state sync, WebSocket infrastructure | Single-user sufficient for AI review workflow. |
| **Full DICOM Tag Editor** | Rarely needed, risk of data corruption | Read-only metadata display if needed. |
| **Automatic Lesion Detection (Beyond Segmentation)** | Model doesn't do detection, only segmentation | Display what the model provides, don't overstate capabilities. |
| **Cine/Video Playback** | Unnecessary for static MRI review | Reserve for cardiac or dynamic studies if ever needed. |
| **Complex Windowing Presets Library** | Brain MRI needs 2-3 presets max | Provide brain, bone, soft tissue. Let users adjust from there. |

---

## Feature Dependencies

Understanding dependencies helps sequence implementation correctly.

```
Core Dependencies:
  File Loading (NIfTI/DICOM parser)
    |
    v
  Volume Data in Memory
    |
    +---> 2D Slice Extraction ---> Canvas Rendering ---> Window/Level
    |                                    |
    |                                    v
    |                              Zoom/Pan
    |
    +---> Segmentation Loading ---> Overlay Rendering ---> Region Toggles
                                          |
                                          v
                                    Opacity Control

UI Dependencies:
  Study Browser
    |
    v
  Series Selector ---> Viewport ---> Slice Navigator
    |
    v
  Patient/Study Metadata Display

Backend Dependencies:
  File Storage ---> API Endpoints ---> Frontend Fetch
    |
    v
  Metadata Database (SQLite)
```

### Implementation Order Recommendation

**Phase 1: Core Viewing (Blocking)**
1. Volume loading (NIfTI parser in browser or API endpoint)
2. 2D slice extraction and canvas rendering
3. Window/level adjustment
4. Zoom and pan

**Phase 2: Segmentation (Depends on Phase 1)**
1. Segmentation loading (same format as volume)
2. Overlay rendering with transparency
3. Per-region toggle controls
4. Color legend

**Phase 3: Navigation (Depends on Phase 1)**
1. Multi-planar view switching (axial/sagittal/coronal)
2. Slice position indicator
3. Keyboard shortcuts

**Phase 4: Study Management (Can parallel Phase 2-3)**
1. Study browser UI
2. Series selector with thumbnails
3. Loading indicators

---

## MVP Recommendation

For MVP (v1.0), prioritize in this order:

### Must Ship (Table Stakes)

1. **2D Axial Slice Viewing** - Primary use case
2. **Window/Level** - Required for any medical image viewing
3. **Segmentation Overlay Toggle** - Core differentiator for this product
4. **Per-Region Toggles** - Required per PROJECT.md
5. **Study Browser** - Need to select what to view
6. **Series Selector** - Choose between T1/T1c/T2/FLAIR

### Should Ship (High-Value, Low-Complexity)

7. **Zoom and Pan** - Table stakes, low effort
8. **Opacity Control** - Single slider, high value
9. **Color Legend** - Essential for understanding overlay
10. **Orientation Labels** - Professional appearance
11. **Keyboard Shortcuts** - Low effort, power user value
12. **Slice Position Indicator** - Know where you are

### Could Ship (If Time Permits)

13. **Sagittal/Coronal Views** - Table stakes but can ship after axial works
14. **Series Thumbnails** - Nice to have
15. **Prefetching** - Performance improvement
16. **Screenshot Export** - Low complexity add-on
17. **Metrics Display** - Backend already computes these

### Defer to Post-MVP

- 3D volume rendering
- Full MPR reconstruction
- Annotations and measurements
- Multi-viewport layouts
- Hanging protocols
- On-demand inference
- Multi-user authentication
- Mobile support
- Report generation

---

## Competitive Landscape Reference

For context, here's how features map to existing viewers (based on domain knowledge):

| Feature | OHIF | 3D Slicer | Horos | Hitbase v1 Target |
|---------|------|-----------|-------|-------------------|
| 2D Viewing | Yes | Yes | Yes | Yes |
| 3D Rendering | Yes | Yes | Yes | No |
| MPR | Yes | Yes | Yes | No (basic planes only) |
| Window/Level | Yes | Yes | Yes | Yes |
| Segmentation Overlay | Yes | Yes | Limited | Yes (core focus) |
| Per-Region Toggles | Yes | Yes | No | Yes |
| Study Browser | Yes | No | Yes | Yes |
| Annotations | Yes | Yes | Yes | No |
| Measurements | Yes | Yes | Yes | No |
| Multi-User | No | No | No | No |

**Hitbase Positioning:** Focused, lightweight viewer optimized for AI segmentation review. Not trying to compete with full PACS workstations. Trades feature breadth for simplicity and performance.

---

## Confidence Assessment

| Category | Confidence | Rationale |
|----------|------------|-----------|
| Table Stakes | HIGH | Well-established radiology conventions, consistent across all professional viewers |
| Differentiators | MEDIUM | AI-specific features based on inference of clinical workflow needs |
| Anti-Features | HIGH | Clear v1 scope boundaries defined in PROJECT.md, common overengineering traps |
| Dependencies | HIGH | Standard software architecture patterns |
| MVP Priorities | MEDIUM | Reasonable inference but should validate with actual user feedback |

---

## Sources

- Domain knowledge of medical imaging viewers and DICOM workflows
- PROJECT.md scope definition and constraints
- VIEWER_QUICKSTART.md existing OHIF-based workflow
- ARCHITECTURE.md system structure
- CLAUDE.md project requirements

**Note:** WebSearch was unavailable during this research. Findings are based on domain expertise and may benefit from validation against current market analysis and user research.

---

*Feature landscape analysis: 2026-01-20*
