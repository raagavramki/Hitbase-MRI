# Technology Stack

**Project:** Hitbase MRI Custom Viewer
**Researched:** 2026-01-20
**Confidence:** MEDIUM (based on training data to May 2025, web verification unavailable)

## Executive Summary

Building a custom medical imaging viewer requires adding WebGL rendering, NIfTI/DICOM parsing, and React frontend capabilities to the existing FastAPI backend. The recommended stack prioritizes **Cornerstone3D** over vtk.js for 2D slice viewing because it is purpose-built for medical imaging workflows and has simpler integration for the required features (slice viewing, window/level, segmentation overlays).

## Existing Stack (DO NOT CHANGE)

| Technology | Version | Purpose | Status |
|------------|---------|---------|--------|
| FastAPI | 0.104.1 | REST API framework | Existing |
| Uvicorn | 0.24.0 | ASGI server | Existing |
| PyDICOM | 2.4.3 | DICOM read/write | Existing |
| HighDICOM | 0.22.0 | DICOM SEG creation | Existing |
| NiBabel | 5.1.0 | NIfTI read/write | Existing |
| NumPy | 1.24.3 | Array operations | Existing |
| Pydantic | 2.5.0 | Data validation | Existing |
| Requests | 2.31.0 | HTTP client | Existing |
| python-multipart | 0.0.6 | File uploads | Existing |

## Recommended Stack Additions

### Frontend Core

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| React | 18.x | UI framework | Standard choice, excellent TypeScript support, large ecosystem |
| TypeScript | 5.x | Type safety | Catches errors at compile time, better DX with medical imaging APIs |
| Vite | 5.x | Build tool | Fast HMR, ESM-native, simpler config than webpack |

**Rationale:** React 18 with TypeScript provides a stable, well-documented foundation. Vite is the modern standard for React build tooling, replacing Create React App which is no longer recommended.

### WebGL Medical Imaging - PRIMARY RECOMMENDATION

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| @cornerstonejs/core | 1.x | Image rendering engine | Purpose-built for medical imaging, handles DICOM metadata natively |
| @cornerstonejs/tools | 1.x | Interaction tools | Window/level, pan, zoom, measurement built-in |
| @cornerstonejs/streaming-image-volume-loader | 1.x | Volume loading | Progressive loading for large datasets |
| @cornerstonejs/dicom-image-loader | 1.x | DICOM parsing | Browser-side DICOM decoding |
| @cornerstonejs/nifti-volume-loader | 1.x | NIfTI loading | Native NIfTI support without conversion |

**Why Cornerstone3D over vtk.js:**

| Criterion | Cornerstone3D | vtk.js |
|-----------|---------------|--------|
| Medical imaging focus | Purpose-built | General scientific viz |
| 2D slice viewing | Excellent, primary use case | Supported but secondary |
| Window/level | Built-in tool | Manual implementation |
| Segmentation overlays | Native support | Manual layering |
| DICOM metadata handling | Native | Requires additional work |
| Learning curve | Moderate (medical-specific API) | Steeper (general 3D API) |
| Documentation | Medical imaging focused | Scientific visualization focused |
| Community | OHIF ecosystem | Kitware ecosystem |

**Confidence: MEDIUM** - Cornerstone3D (successor to Cornerstone.js) was actively developed through May 2025. Version numbers should be verified against npm before implementation.

### Alternative: vtk.js (NOT RECOMMENDED for v1)

| Technology | Version | Purpose | When to use |
|------------|---------|---------|-------------|
| @kitware/vtk.js | 29.x | Volume rendering | If 3D rendering needed in v2 |
| itk-wasm | 1.x | Image processing | If advanced processing needed |

**Why NOT vtk.js for v1:**
- Overkill for 2D slice viewing
- More complex API for simple use cases
- Window/level and segmentation overlays require more custom code
- Better suited for 3D volume rendering (which is out of scope for v1)

### State Management

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Zustand | 4.x | State management | Minimal boilerplate, TypeScript-friendly, simple mental model |

**Rationale:** Redux is overkill for this application. Zustand provides sufficient state management with less ceremony. Viewer state (current slice, window/level settings, visible overlays) is straightforward.

**What NOT to add:** Redux, MobX, Recoil - unnecessarily complex for this use case.

### HTTP Client (Frontend)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Native fetch | - | HTTP requests | Built into browsers, no dependency needed |
| TanStack Query | 5.x | Server state | Caching, background refetch, loading states |

**Rationale:** TanStack Query (formerly React Query) handles the complexity of server state (studies list, volume data fetching) while keeping the dependency footprint small.

### Styling

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Tailwind CSS | 3.x | Utility styling | Fast iteration, no CSS file proliferation |

**Alternative considered:** CSS Modules - would also work, but Tailwind accelerates UI development.

### Database (Backend)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| SQLite | - | Metadata storage | Zero infrastructure, included in Python stdlib |
| aiosqlite | 0.19.x | Async SQLite | Non-blocking database access for FastAPI |
| SQLAlchemy | 2.x | ORM | Type-safe queries, migration support |
| Alembic | 1.x | Migrations | Schema versioning |

**Rationale:** SQLite is explicitly chosen in PROJECT.md for v1. It's sufficient for single-user and avoids infrastructure complexity. SQLAlchemy 2.x provides async support and type hints.

**What NOT to add:** PostgreSQL, Redis - out of scope per PROJECT.md, adds infrastructure complexity.

### File Handling (Backend Additions)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| aiofiles | 23.x | Async file I/O | Non-blocking file operations |
| python-magic | 0.4.x | File type detection | Validate uploaded files are NIfTI/DICOM |

**Rationale:** Large volume files (100MB+) should not block the event loop. python-magic provides reliable file type detection beyond extension checking.

## Integration Architecture

```
Frontend (React + Cornerstone3D)
    |
    | HTTP/REST (JSON metadata)
    | Binary (volume data via streaming)
    |
Backend (FastAPI)
    |
    |-- SQLite (metadata: studies, series, instances)
    |-- Filesystem (volume files: .nii.gz, .dcm)
    |-- NiBabel (NIfTI processing)
    |-- PyDICOM (DICOM processing)
```

### Data Flow for Volume Viewing

1. **Study List:** `GET /api/v2/studies` -> JSON metadata from SQLite
2. **Series List:** `GET /api/v2/studies/{id}/series` -> JSON metadata
3. **Volume Data:** `GET /api/v2/series/{id}/volume` -> Binary volume (NIfTI or raw array)
4. **Segmentation:** `GET /api/v2/series/{id}/segmentation` -> Binary segmentation mask

**Key decision:** Serve volumes as binary arrays (not DICOM) for simplicity. Backend converts DICOM to arrays on ingest. Frontend receives format-agnostic volumetric data.

## What NOT to Add

| Technology | Reason |
|------------|--------|
| OHIF Viewer | Being replaced, not extended |
| Orthanc | Being replaced, not extended |
| PostgreSQL | SQLite sufficient for v1 single-user |
| Redis | No caching layer needed for v1 |
| GraphQL | REST sufficient, adds complexity |
| WebSocket | Polling sufficient for v1, no real-time needs |
| Next.js | SPA sufficient, SSR not needed |
| Electron | Browser-based, no desktop packaging needed |
| vtk.js | 3D rendering out of scope for v1 |
| Three.js | General 3D, not medical imaging specific |

## Installation Commands

### Backend (additions to existing requirements.txt)

```bash
# Add to api/requirements.txt
aiosqlite>=0.19.0
SQLAlchemy>=2.0.0
alembic>=1.12.0
aiofiles>=23.0.0
python-magic>=0.4.27
```

### Frontend (new package.json)

```bash
# Initialize new frontend
npm create vite@latest viewer -- --template react-ts
cd viewer

# Core
npm install react@18 react-dom@18

# Cornerstone3D (medical imaging)
npm install @cornerstonejs/core @cornerstonejs/tools
npm install @cornerstonejs/streaming-image-volume-loader
npm install @cornerstonejs/dicom-image-loader
npm install @cornerstonejs/nifti-volume-loader

# State & data fetching
npm install zustand @tanstack/react-query

# Styling
npm install -D tailwindcss postcss autoprefixer

# Development
npm install -D typescript @types/react @types/react-dom
```

## Version Verification Needed

**IMPORTANT:** The following versions are based on training data through May 2025. Before implementation, verify current versions:

| Package | Claimed Version | Verify At |
|---------|-----------------|-----------|
| @cornerstonejs/core | 1.x | https://www.npmjs.com/package/@cornerstonejs/core |
| @cornerstonejs/tools | 1.x | https://www.npmjs.com/package/@cornerstonejs/tools |
| @cornerstonejs/nifti-volume-loader | 1.x | https://www.npmjs.com/package/@cornerstonejs/nifti-volume-loader |
| Vite | 5.x | https://www.npmjs.com/package/vite |
| TanStack Query | 5.x | https://www.npmjs.com/package/@tanstack/react-query |
| SQLAlchemy | 2.x | https://pypi.org/project/SQLAlchemy/ |

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| React + Vite | HIGH | Well-established, stable |
| Cornerstone3D recommendation | MEDIUM | Logical choice for medical imaging, version verification needed |
| Cornerstone3D NIfTI support | MEDIUM | Existed in May 2025, verify current loader availability |
| SQLite + SQLAlchemy | HIGH | Stable, well-documented |
| Frontend state (Zustand) | HIGH | Stable, simple API |

## Open Questions for Implementation Phase

1. **Cornerstone3D NIfTI loader:** Verify `@cornerstonejs/nifti-volume-loader` package exists and supports the volume format. Fallback: backend converts NIfTI to raw arrays.

2. **Large volume streaming:** May need chunked transfer for volumes >100MB. Cornerstone3D supports progressive loading but implementation details should be verified.

3. **Segmentation overlay format:** Cornerstone3D expects segmentation in specific format. May need backend to prepare segmentation data structure.

## Sources

- Cornerstone3D documentation (training data, May 2025)
- vtk.js documentation (training data, May 2025)
- FastAPI async patterns (training data, May 2025)
- SQLAlchemy 2.0 documentation (training data, May 2025)

**Note:** Web verification was unavailable during this research. All recommendations should be validated against current documentation before implementation.
