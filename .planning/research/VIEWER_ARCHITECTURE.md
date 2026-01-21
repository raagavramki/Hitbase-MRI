# Architecture Patterns: Custom WebGL Medical Viewer

**Domain:** Medical imaging viewer (MRI brain tumor segmentation)
**Researched:** 2026-01-20
**Confidence:** MEDIUM (based on training data about medical imaging libraries; recommend verifying library versions)

## Executive Summary

This document outlines the architecture for a custom WebGL-based medical imaging viewer to replace the OHIF + Orthanc stack. The custom viewer integrates directly with the existing FastAPI backend and eliminates the Docker dependency for Orthanc, providing a lighter-weight solution optimized for the BraTS segmentation workflow.

The architecture follows a three-tier pattern: React frontend with WebGL rendering, FastAPI backend for data serving and business logic, and filesystem + SQLite for persistence. The key insight is that for this specific use case (single-user/small-team viewing of NIfTI files with segmentation overlays), a purpose-built viewer is simpler than adapting the full DICOM/PACS ecosystem.

---

## Recommended Architecture

```
+------------------------------------------------------------------+
|                        BROWSER (React)                            |
+------------------------------------------------------------------+
|  +-------------------+  +-------------------+  +----------------+ |
|  |   Viewer Panel    |  |   Controls Panel  |  |  Sidebar       | |
|  |   (WebGL Canvas)  |  |   (Slice/Window)  |  |  (Patient List)| |
|  +-------------------+  +-------------------+  +----------------+ |
|           |                     |                      |          |
|  +--------------------------------------------------------------+ |
|  |              State Management (Zustand or Context)            | |
|  +--------------------------------------------------------------+ |
|           |                     |                      |          |
|  +--------------------------------------------------------------+ |
|  |              Volume Data Cache (IndexedDB + Memory)           | |
|  +--------------------------------------------------------------+ |
+------------------------------------------------------------------+
                              |
                         HTTP/REST
                              |
+------------------------------------------------------------------+
|                     BACKEND (FastAPI)                             |
+------------------------------------------------------------------+
|  +-------------------+  +-------------------+  +----------------+ |
|  |   Volume API      |  |   Metadata API    |  |  Upload API    | |
|  |   /api/volumes/*  |  |   /api/studies/*  |  |  /api/upload/* | |
|  +-------------------+  +-------------------+  +----------------+ |
|           |                     |                      |          |
|  +--------------------------------------------------------------+ |
|  |              Volume Processing Service                        | |
|  |   - NIfTI loading (nibabel)                                   | |
|  |   - DICOM loading (pydicom)                                   | |
|  |   - Slice extraction                                          | |
|  |   - Colormap application                                      | |
|  +--------------------------------------------------------------+ |
|           |                     |                      |          |
|  +--------------------------------------------------------------+ |
|  |              Storage Layer                                    | |
|  |   - SQLite (metadata, study/series/instance relationships)    | |
|  |   - Filesystem (raw volume files)                             | |
|  +--------------------------------------------------------------+ |
+------------------------------------------------------------------+
```

---

## Component Boundaries

### Frontend Components

| Component | Responsibility | Communicates With |
|-----------|----------------|-------------------|
| `<VolumeViewer>` | WebGL canvas for 2D slice rendering | State store, Volume cache |
| `<SliceControls>` | Slice index, orientation (axial/coronal/sagittal) | State store |
| `<WindowingControls>` | Window/level adjustment | State store |
| `<SegmentationOverlay>` | Render segmentation mask with colors | VolumeViewer, State store |
| `<PatientSidebar>` | Patient/study list, selection | Backend API, State store |
| `<UploadModal>` | NIfTI/DICOM file upload | Backend API |
| `<VolumeCache>` | IndexedDB wrapper for volume data | Backend API, VolumeViewer |

### Backend Components

| Component | Responsibility | Communicates With |
|-----------|----------------|-------------------|
| `VolumeRouter` | REST endpoints for volume data | VolumeService |
| `MetadataRouter` | REST endpoints for study/series metadata | MetadataService, SQLite |
| `UploadRouter` | File upload handling | VolumeService, FileStorage |
| `VolumeService` | NIfTI/DICOM loading, slice extraction, preprocessing | nibabel, pydicom, numpy |
| `MetadataService` | CRUD for studies, series, patients | SQLite database |
| `FileStorage` | Filesystem abstraction for volume files | Local filesystem |

---

## Data Flow: Upload to Rendering

### 1. File Upload Flow

```
User drops NIfTI file
         |
         v
+------------------+
| UploadModal      |  FormData with file
+------------------+
         |
         v (POST /api/upload/nifti)
+------------------+
| UploadRouter     |  Receive multipart file
+------------------+
         |
         v
+------------------+
| VolumeService    |  1. Save to temp location
|                  |  2. Load with nibabel
|                  |  3. Extract geometry (affine, shape, spacing)
|                  |  4. Move to permanent storage
+------------------+
         |
         v
+------------------+
| MetadataService  |  Create study/series/instance records
+------------------+
         |
         v
+------------------+
| SQLite           |  Persist metadata with generated UIDs
+------------------+
         |
         v (Response: study_id, series_id)
+------------------+
| Frontend         |  Add to patient list, auto-select
+------------------+
```

### 2. Volume Loading Flow

```
User selects patient/study
         |
         v
+------------------+
| PatientSidebar   |  Dispatch: loadStudy(study_id)
+------------------+
         |
         v
+------------------+
| State Store      |  Set loading state
+------------------+
         |
         v (GET /api/volumes/{volume_id}/metadata)
+------------------+
| MetadataRouter   |  Return: shape, spacing, modality, seg_info
+------------------+
         |
         v
+------------------+
| VolumeCache      |  Check IndexedDB for cached slices
+------------------+
         |
    [Cache miss]
         |
         v (GET /api/volumes/{volume_id}/data?format=raw)
+------------------+
| VolumeRouter     |  Stream binary volume data (uint16/float32)
+------------------+
         |
         v
+------------------+
| VolumeCache      |  1. Store in IndexedDB
|                  |  2. Create Float32Array in memory
+------------------+
         |
         v
+------------------+
| VolumeViewer     |  Create WebGL texture, render slice
+------------------+
```

### 3. Slice Rendering Flow

```
User changes slice index or orientation
         |
         v
+------------------+
| SliceControls    |  Dispatch: setSlice(index, orientation)
+------------------+
         |
         v
+------------------+
| State Store      |  Update currentSlice, currentOrientation
+------------------+
         |
         v
+------------------+
| VolumeViewer     |  1. Extract 2D slice from 3D array
|                  |  2. Apply window/level transform
|                  |  3. Update WebGL texture
|                  |  4. Render with shaders
+------------------+
         |
         v (if segmentation loaded)
+------------------+
| SegmentationOverlay |  1. Extract matching seg slice
|                     |  2. Apply colormap (ET=red, etc.)
|                     |  3. Composite with alpha
+------------------+
```

---

## API Contract Patterns

### Volume Metadata Endpoint

```http
GET /api/volumes/{volume_id}/metadata
```

**Response:**
```json
{
  "volume_id": "vol_abc123",
  "study_id": "study_xyz",
  "series_id": "series_001",
  "modality": "MR",
  "modality_type": "t1c",
  "shape": [240, 240, 155],
  "spacing": [1.0, 1.0, 1.0],
  "origin": [-120.0, -120.0, -77.5],
  "direction_cosines": [1, 0, 0, 0, 1, 0, 0, 0, 1],
  "data_type": "float32",
  "min_value": 0.0,
  "max_value": 4095.0,
  "window_center": 2048.0,
  "window_width": 4096.0,
  "has_segmentation": true,
  "segmentation_id": "seg_def456"
}
```

### Volume Data Endpoint (Binary)

```http
GET /api/volumes/{volume_id}/data?format=raw&dtype=float32
```

**Response:** Binary blob of volume data

**Headers:**
```
Content-Type: application/octet-stream
Content-Length: {bytes}
X-Volume-Shape: 240,240,155
X-Volume-Dtype: float32
```

### Slice Endpoint (Optional - for lazy loading)

```http
GET /api/volumes/{volume_id}/slice?orientation=axial&index=77
```

**Response:**
```json
{
  "slice_data": "<base64-encoded PNG or raw>",
  "index": 77,
  "orientation": "axial",
  "shape": [240, 240]
}
```

### Segmentation Colormap Endpoint

```http
GET /api/segmentations/{seg_id}/colormap
```

**Response:**
```json
{
  "segments": [
    {"label": 1, "name": "ET", "color": "#FF0000", "opacity": 0.6},
    {"label": 2, "name": "SNFH", "color": "#FFFF00", "opacity": 0.6},
    {"label": 3, "name": "NETC", "color": "#00FF00", "opacity": 0.6},
    {"label": 4, "name": "RC", "color": "#0000FF", "opacity": 0.6}
  ]
}
```

### Study Listing Endpoint

```http
GET /api/studies?patient_id={patient_id}
```

**Response:**
```json
{
  "studies": [
    {
      "study_id": "study_xyz",
      "patient_id": "BraTS-GLI-00005-100",
      "study_date": "2026-01-20",
      "description": "Brain MRI with segmentation",
      "series": [
        {
          "series_id": "series_001",
          "modality": "MR",
          "modality_type": "t1n",
          "description": "T1-weighted",
          "num_instances": 155
        },
        {
          "series_id": "series_002",
          "modality": "MR",
          "modality_type": "t1c",
          "description": "T1-weighted with contrast",
          "num_instances": 155
        }
      ],
      "has_segmentation": true
    }
  ]
}
```

---

## Technology Choices

### Frontend

| Component | Recommended | Rationale |
|-----------|-------------|-----------|
| Framework | React 18+ | Existing team familiarity, excellent ecosystem |
| State | Zustand | Simpler than Redux, good for medical imaging state patterns |
| WebGL | Raw WebGL2 or Three.js | THREE.js adds overhead but simplifies texture management |
| Styling | Tailwind CSS | Rapid UI development, consistent styling |
| Build | Vite | Fast HMR, good TypeScript support |

**WebGL Rendering Approach:**

For 2D slice viewing, raw WebGL2 is recommended over full 3D libraries:

```typescript
// Simplified WebGL2 slice renderer
class SliceRenderer {
  private gl: WebGL2RenderingContext;
  private texture: WebGLTexture;
  private program: WebGLProgram;

  updateSlice(sliceData: Float32Array, width: number, height: number) {
    // Upload slice as R32F texture
    this.gl.texImage2D(
      this.gl.TEXTURE_2D, 0, this.gl.R32F,
      width, height, 0,
      this.gl.RED, this.gl.FLOAT, sliceData
    );
  }

  render(windowCenter: number, windowWidth: number) {
    // Fragment shader applies windowing transform
    this.gl.uniform1f(this.uWindowCenter, windowCenter);
    this.gl.uniform1f(this.uWindowWidth, windowWidth);
    this.gl.drawArrays(this.gl.TRIANGLE_STRIP, 0, 4);
  }
}
```

### Backend

| Component | Recommended | Rationale |
|-----------|-------------|-----------|
| Framework | FastAPI (existing) | Already in place, async support |
| Volume I/O | nibabel, pydicom | Already in requirements |
| Database | SQLite | Lightweight, no extra service, portable |
| Binary streaming | Starlette StreamingResponse | Efficient large file transfer |

### Persistence

| Data Type | Storage | Format |
|-----------|---------|--------|
| Volume files | Filesystem | Original NIfTI/DICOM |
| Processed cache | Filesystem | NumPy .npy or raw binary |
| Metadata | SQLite | Normalized tables |
| Frontend cache | IndexedDB | Binary blobs |

---

## Database Schema (SQLite)

```sql
-- Patients table
CREATE TABLE patients (
    patient_id TEXT PRIMARY KEY,
    patient_name TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Studies table
CREATE TABLE studies (
    study_id TEXT PRIMARY KEY,
    patient_id TEXT REFERENCES patients(patient_id),
    study_date DATE,
    study_description TEXT,
    -- Preserve DICOM UIDs when available
    dicom_study_uid TEXT UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Series table
CREATE TABLE series (
    series_id TEXT PRIMARY KEY,
    study_id TEXT REFERENCES studies(study_id),
    modality TEXT NOT NULL,  -- MR, CT, SEG
    modality_type TEXT,       -- t1n, t1c, t2w, t2f for MR
    series_description TEXT,
    dicom_series_uid TEXT UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Volumes table (the actual image data reference)
CREATE TABLE volumes (
    volume_id TEXT PRIMARY KEY,
    series_id TEXT REFERENCES series(series_id),
    file_path TEXT NOT NULL,
    file_format TEXT NOT NULL,  -- nifti, dicom
    shape_x INTEGER NOT NULL,
    shape_y INTEGER NOT NULL,
    shape_z INTEGER NOT NULL,
    spacing_x REAL,
    spacing_y REAL,
    spacing_z REAL,
    origin_x REAL,
    origin_y REAL,
    origin_z REAL,
    data_type TEXT,  -- float32, uint16
    min_value REAL,
    max_value REAL,
    -- Link to segmentation if this is an image volume
    segmentation_id TEXT REFERENCES volumes(volume_id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Segmentation labels metadata
CREATE TABLE segmentation_labels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id TEXT REFERENCES volumes(volume_id),
    label_value INTEGER NOT NULL,
    label_name TEXT NOT NULL,
    color_hex TEXT NOT NULL,
    opacity REAL DEFAULT 0.6
);
```

---

## Integration with Existing Code

### Files to Modify

| File | Modification |
|------|--------------|
| `api/main.py` | Add new routers, remove Orthanc dependency |
| `api/dicom_converter.py` | Keep for DICOM import, modify output to use new storage |

### New Files to Create

| File | Purpose |
|------|---------|
| `api/routers/volumes.py` | Volume data API |
| `api/routers/metadata.py` | Study/series metadata API |
| `api/routers/upload.py` | File upload handling |
| `api/services/volume_service.py` | Volume loading and processing |
| `api/services/metadata_service.py` | Database operations |
| `api/database.py` | SQLite connection and migrations |
| `api/models/schemas.py` | Pydantic models for API |
| `frontend/` | New React application |

### Preserving Existing Functionality

The existing `dicom_converter.py` should be preserved and adapted:

```python
# api/services/volume_service.py
from dicom_converter import extract_dicom_geometry  # Reuse geometry extraction

class VolumeService:
    def load_nifti(self, file_path: str) -> VolumeData:
        """Load NIfTI file and extract metadata."""
        nii = nib.load(file_path)
        data = nii.get_fdata()
        affine = nii.affine

        # Use existing geometry extraction logic
        spacing = np.abs(np.diag(affine[:3, :3]))
        origin = affine[:3, 3]

        return VolumeData(
            data=data,
            shape=data.shape,
            spacing=tuple(spacing),
            origin=tuple(origin),
            affine=affine
        )
```

---

## Build Order (Suggested Phases)

### Phase 1: Backend Data Layer (Foundation)

**Goal:** Replace filesystem-only storage with structured metadata.

1. Create SQLite database schema and migrations
2. Create `MetadataService` with CRUD operations
3. Create `VolumeService` for NIfTI loading (extract from existing code)
4. Create volume metadata endpoint
5. Create binary volume data endpoint
6. **Test:** Load existing NIfTI files, verify metadata extraction

**Dependencies:** None (standalone backend work)

### Phase 2: Minimal Viewer (MVP)

**Goal:** Display a single slice with basic navigation.

1. Set up React + Vite project in `frontend/`
2. Create WebGL2 slice renderer
3. Create `<VolumeViewer>` component
4. Create `<SliceControls>` component
5. Implement volume data fetching
6. **Test:** Load volume from API, navigate slices

**Dependencies:** Phase 1 backend endpoints

### Phase 3: Windowing and Orientation

**Goal:** Add window/level controls and multi-planar viewing.

1. Create `<WindowingControls>` component
2. Implement windowing in WebGL shader
3. Add axial/coronal/sagittal orientation switching
4. Add keyboard shortcuts (scroll for slice, W/L adjustment)
5. **Test:** Compare windowing output with reference viewer

**Dependencies:** Phase 2 viewer

### Phase 4: Segmentation Overlay

**Goal:** Render tumor segmentation with color-coded regions.

1. Create `<SegmentationOverlay>` component
2. Load segmentation volume alongside image volume
3. Implement alpha-blended overlay rendering
4. Create segment visibility toggles
5. Use existing BraTS colors (ET=red, SNFH=yellow, NETC=green, RC=blue)
6. **Test:** Verify overlay alignment with existing OHIF output

**Dependencies:** Phase 3 viewer

### Phase 5: Study Management

**Goal:** Patient/study list and file upload.

1. Create `<PatientSidebar>` component
2. Implement study listing API
3. Create `<UploadModal>` for NIfTI files
4. Implement upload API with metadata extraction
5. Add caching layer (IndexedDB)
6. **Test:** Full workflow: upload -> view -> navigate

**Dependencies:** Phase 4 overlay

### Phase 6: Polish and Integration

**Goal:** Production-ready viewer replacing OHIF.

1. Add loading states and error handling
2. Implement crosshair synchronization across orientations
3. Add measurement tools (ruler, annotations)
4. Performance optimization (Web Workers for data processing)
5. Remove Orthanc/OHIF dependencies from docker-compose
6. Update documentation

**Dependencies:** All previous phases

---

## Anti-Patterns to Avoid

### Anti-Pattern 1: Full DICOM Implementation

**What:** Building a complete DICOM server with C-STORE, QIDO-RS, WADO-RS.

**Why bad:** Enormous complexity for single-use-case viewer. DICOM standard has thousands of pages.

**Instead:** Simple REST API serving volume data. Preserve DICOM UIDs as metadata when importing, but don't implement full DICOM protocols.

### Anti-Pattern 2: Server-Side Rendering of Slices

**What:** Rendering slices as images (PNG/JPEG) on the server.

**Why bad:**
- Latency on every slice change
- Server CPU/memory load
- Loses precision for windowing

**Instead:** Transfer raw binary data to frontend, render with WebGL. This allows instant slice navigation and client-side windowing.

### Anti-Pattern 3: Single Large JSON Response

**What:** Returning entire volume as base64-encoded JSON.

**Why bad:**
- 33% size overhead from base64
- JSON parsing is slow for large data
- Memory spikes from string manipulation

**Instead:** Binary streaming with `Content-Type: application/octet-stream`. Frontend uses `ArrayBuffer` directly.

### Anti-Pattern 4: Complex State Management

**What:** Redux with actions/reducers/middleware for viewer state.

**Why bad:** Overengineered for this use case. Medical viewer state is mostly:
- Current volume
- Current slice index
- Window/level values
- Visible segments

**Instead:** Zustand or React Context. Single store with simple setters.

---

## Scalability Considerations

| Concern | Single User | 10 Users | 100+ Users |
|---------|-------------|----------|------------|
| Storage | Local filesystem | Shared filesystem or NFS | Object storage (S3/GCS) |
| Database | SQLite file | SQLite (still fine) | PostgreSQL |
| Caching | Memory + IndexedDB | Add Redis for shared cache | CDN for static volumes |
| Compute | Single FastAPI process | Uvicorn workers | Kubernetes pods |
| Auth | None or basic | JWT tokens | OAuth2/OIDC |

For the current use case (small team, local deployment), SQLite + filesystem is sufficient and recommended.

---

## Confidence Assessment

| Area | Level | Reason |
|------|-------|--------|
| Architecture pattern | HIGH | Standard three-tier, proven for medical imaging |
| WebGL rendering approach | MEDIUM | Based on training knowledge of medical imaging libraries; verify library APIs |
| API contract design | HIGH | RESTful patterns, matches existing FastAPI style |
| Database schema | HIGH | Standard relational design for DICOM-like hierarchy |
| Build order | HIGH | Dependencies clearly mapped |
| Library versions | LOW | Versions based on training data, verify current releases |

---

## Sources and References

**Training-based knowledge (verify with current documentation):**
- nibabel: NIfTI loading, affine matrix handling
- pydicom: DICOM parsing, geometry extraction
- FastAPI: async endpoints, streaming responses
- WebGL2: Texture formats (R32F), shader-based windowing
- React: Component patterns, hooks
- SQLite: Lightweight embedded database

**Existing codebase references:**
- `api/dicom_converter.py`: Geometry extraction from NIfTI affine (lines 68-97)
- `api/main.py`: FastAPI patterns, CORS configuration
- `code/data_handling.py`: NIfTI loading patterns with MONAI

**Recommendations for verification:**
1. Check cornerstone3D (https://cornerstonejs.org) for latest WebGL medical imaging patterns
2. Verify nibabel current API for affine handling
3. Review FastAPI StreamingResponse documentation for binary data

---

## Summary for Roadmap

**Recommended phase structure:**

1. **Phase: Data Layer** - SQLite + metadata extraction (backend-only, testable independently)
2. **Phase: Minimal Viewer** - WebGL slice rendering (visual verification milestone)
3. **Phase: Windowing** - Window/level controls (medical imaging requirement)
4. **Phase: Segmentation** - Overlay rendering (core feature parity with OHIF)
5. **Phase: Study Management** - Upload and navigation (user workflow complete)
6. **Phase: Polish** - Error handling, performance (production readiness)

**Phase ordering rationale:**
- Backend data layer must be first (foundation for all API calls)
- Minimal viewer second to get visual feedback early
- Segmentation before study management because it's the core differentiator
- Polish last (don't optimize prematurely)

**Research flags for phases:**
- Phase 2 (Minimal Viewer): May need deeper research on WebGL2 texture formats if using 16-bit data
- Phase 4 (Segmentation): Verify alpha blending approach matches OHIF output
