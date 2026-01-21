# Hitbase MRI Viewer - Frontend

React + TypeScript frontend for medical imaging MRI brain tumor segmentation viewer.

## Tech Stack

- **React 18** with TypeScript
- **Vite** - Build tooling
- **Tailwind CSS** - Styling
- **Zustand** - State management
- **TanStack Query** - Data fetching and caching
- **Cornerstone3D** - WebGL medical imaging (Phase 4B)

## Project Structure

```
frontend/
├── src/
│   ├── components/          # React components
│   │   ├── VolumeViewer.tsx          # Main 2D slice viewer
│   │   ├── SliceControls.tsx         # Slice navigation
│   │   ├── WindowingControls.tsx     # Window/Level adjustment
│   │   ├── SegmentationOverlay.tsx   # Overlay controls
│   │   ├── PatientSidebar.tsx        # Study browser
│   │   └── UploadModal.tsx           # File upload
│   ├── hooks/               # TanStack Query hooks
│   │   ├── useSliceData.ts           # Slice fetching with LRU cache
│   │   ├── useVolumeData.ts          # Volume metadata
│   │   └── useStudyList.ts           # Study/patient queries
│   ├── lib/                 # Utilities
│   │   ├── api-client.ts             # Centralized API client
│   │   └── slice-cache.ts            # LRU cache for slices
│   ├── store/               # Zustand state
│   │   └── viewer-store.ts           # Global viewer state
│   ├── types/               # TypeScript types
│   │   └── api.ts                    # API types + binary contract
│   ├── styles/
│   │   └── globals.css               # Tailwind + custom styles
│   ├── App.tsx              # Main application
│   └── main.tsx             # Entry point
├── package.json
├── vite.config.ts           # Vite config with proxy
├── tailwind.config.js       # Tailwind theme
└── tsconfig.json            # TypeScript config
```

## Setup

### Prerequisites

- Node.js 18+ and npm
- Backend API running at `http://localhost:8000`

### Installation

```bash
cd frontend
npm install
```

### Development

Start the dev server (proxies `/api` to backend):

```bash
npm run dev
```

Frontend will be available at `http://localhost:5173`

### Build

```bash
npm run build
```

Output will be in `dist/`

## Key Features (Phase 4A)

### Binary Data Contract

All slice data is transferred as raw binary with explicit headers:

```
X-Volume-Shape: "512,512"
X-Volume-Dtype: "float32"
X-Slice-Index: "77"
X-Slice-Axis: "axial"
X-Total-Slices: "155"
X-Endian: "little"
X-Intensity-Range: "0.0,4095.0"
```

### LRU Slice Cache

Client-side LRU cache (128 slices max) prevents redundant fetches:

```typescript
const sliceCache = new LRUSliceCache(128);
```

Query keys exclude Window/Level (display transform, not data).

### Prefetching

Prefetches ±2 slices for smooth scrolling:

```typescript
useEffect(() => {
  const prefetchKeys = sliceCache.getPrefetchKeys(volumeId, axis, index, totalSlices, 2);
  prefetchKeys.forEach((key) => queryClient.prefetchQuery({ ... }));
}, [index]);
```

### Vite Proxy

All API calls go through `/api` prefix (no hardcoded URLs):

```typescript
// vite.config.ts
server: {
  proxy: {
    '/api': { target: 'http://localhost:8000' }
  }
}
```

## Components

### VolumeViewer

Core 2D slice rendering with Canvas API:
- Window/Level adjustment via mouse drag
- Zoom (mouse wheel) and pan (middle/right drag)
- Orientation labels (L/R/A/P)
- Voxel info overlay

### SliceControls

Slice navigation:
- Slider with visual progress
- Previous/Next buttons
- Keyboard shortcuts (↑↓, W/S)
- Slice position indicator

### WindowingControls

Window/Level presets and reset:
- Brain (W:80/L:40)
- Bone (W:2000/L:400)
- Soft Tissue (W:400/L:40)
- Reset to defaults

### SegmentationOverlay

Segmentation controls (Phase 4B):
- Global toggle
- Per-region toggles (ET, SNFH, NETC, RC)
- Opacity slider
- Color legend

### PatientSidebar

Study browser:
- Study list with patient info
- Series selector
- Upload button

### UploadModal

NIfTI file upload:
- Drag-and-drop support
- Patient ID and metadata input
- Progress indication

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| ↑/↓ or W/S | Next/previous slice |
| Space | Toggle segmentation (Phase 4B) |
| R | Reset window/level |
| 1-4 | Toggle individual segments (Phase 4B) |
| +/- | Zoom in/out |

## Phase 4A Acceptance Criteria

- [x] Study list loads and displays
- [x] Viewer renders axial slice 0
- [x] Slice navigation works (scroll wheel, slider, arrow keys)
- [x] Window/Level works via mouse drag and reset button
- [x] Prefetch ±2 slices in background
- [x] No full-volume fetches for core viewing
- [x] LRU cache prevents redundant slice fetches

## Next Steps (Phase 4B)

- [ ] Implement actual segmentation rendering on canvas
- [ ] Fetch segmentation colormap from API
- [ ] Overlay segmentation with per-region visibility
- [ ] Add opacity blending
- [ ] Add keyboard shortcuts for segmentation controls

## API Endpoints Used

| Endpoint | Purpose |
|----------|---------|
| `GET /api/studies` | List all studies |
| `GET /api/patients` | List all patients |
| `GET /api/volumes/{id}/metadata` | Get volume geometry, windowing defaults |
| `GET /api/volumes/{id}/slice?index={i}&axis={a}` | Fetch single slice (binary) |
| `GET /api/segmentations/{id}/colormap` | Get segment colors |
| `POST /api/upload` | Upload NIfTI files |

## Development Notes

### Binary Data Handling

```typescript
// Fetch slice as binary
const response = await fetchArrayBuffer('/api/volumes/123/slice?index=77&axis=2');

// Parse headers
const headers = parseSliceHeaders(response.headers);
// { shape: [512, 512], dtype: 'float32', sliceIndex: 77, ... }

// Convert to TypedArray
const buffer = await response.arrayBuffer();
const data = new Float32Array(buffer);
```

### State Management

```typescript
// Zustand store
const { sliceIndex, setSliceIndex, windowLevel, setWindowLevel } = useViewerStore();
```

### Caching Strategy

- **TanStack Query**: Server state (volumes, studies, metadata)
- **LRU Cache**: Slice data (hot path, frequently accessed)
- **Query Keys**: `['slice', volumeId, axis, index]` (no W/L!)

---

*Phase 4A Complete: Core viewing with slice navigation, W/L, and prefetching*
