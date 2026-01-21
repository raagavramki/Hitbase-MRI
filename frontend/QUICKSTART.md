# Hitbase MRI Viewer - Quick Start Guide

## Prerequisites

- Node.js 18+ and npm
- Python 3.9+ (for backend)
- Backend API running at `http://localhost:8000`

## Installation

```bash
cd frontend
npm install
```

## Development

```bash
npm run dev
```

Frontend will be available at `http://localhost:5173`

## First Time Setup

### 1. Start Backend

```bash
cd ../api
python main.py
```

Backend should start at `http://localhost:8000`

### 2. Start Frontend

```bash
cd frontend
npm run dev
```

### 3. Upload Test Data

1. Click "+ Upload NIfTI Files" in sidebar
2. Select 4 MR modalities + 1 segmentation file
3. Enter Patient ID (e.g., `BraTS-001`)
4. Click "Upload"

### 4. View Study

1. Study appears in sidebar with "SEG" badge
2. Click study to expand
3. Click any MR series (T1, T1c, T2, FLAIR)
4. Viewer loads with segmentation overlay

## Basic Usage

### Navigation

- **Scroll Wheel**: Navigate slices
- **Arrow Up/Down**: Next/previous slice
- **W/S Keys**: Next/previous slice
- **Slider**: Jump to specific slice

### Window/Level

- **Left Click + Drag**: Adjust W/L
  - Horizontal drag: Change width (contrast)
  - Vertical drag: Change center (brightness)
- **Preset Buttons**: Brain, Bone, Soft Tissue
- **R Key**: Reset to defaults

### Segmentation

- **Space Key**: Toggle overlay on/off
- **1-4 Keys**: Toggle individual regions
  - 1 = ET (red)
  - 2 = SNFH (yellow)
  - 3 = NETC (green)
  - 4 = RC (blue)
- **Opacity Slider**: Adjust transparency

### Viewport

- **Mouse Wheel**: Zoom in/out
- **+/- Keys**: Zoom in/out
- **Middle/Right Click + Drag**: Pan
- **0 Key**: Reset zoom
- **Esc Key**: Reset zoom and pan

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| ↑ / W | Previous slice |
| ↓ / S | Next slice |
| Space | Toggle segmentation |
| R | Reset Window/Level |
| 1-4 | Toggle segments (ET, SNFH, NETC, RC) |
| + / - | Zoom in/out |
| 0 | Reset zoom |
| Esc | Reset viewport |

## File Structure

```
frontend/
├── src/
│   ├── components/     # React components
│   ├── hooks/          # TanStack Query hooks
│   ├── lib/            # API client, cache
│   ├── store/          # Zustand state
│   ├── types/          # TypeScript types
│   ├── styles/         # Tailwind CSS
│   ├── App.tsx         # Main app
│   └── main.tsx        # Entry point
├── package.json
├── vite.config.ts
└── README.md
```

## Common Issues

### "No studies found"

**Cause:** No data uploaded yet
**Solution:** Use "+ Upload NIfTI Files" button

### "Cannot connect to API"

**Cause:** Backend not running or wrong port
**Solution:** Start backend at `http://localhost:8000`

### Segmentation not showing

**Cause:** Study doesn't have segmentation file
**Solution:** Upload all 5 files (4 MR + 1 SEG)

### Blank canvas

**Cause:** Volume metadata failed to load
**Solution:** Check browser console for errors

## Development Commands

```bash
# Install dependencies
npm install

# Start dev server (with hot reload)
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview

# Type check
npm run type-check

# Lint code
npm run lint
```

## Environment

**Development:**
- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`
- Vite proxy: `/api` → `http://localhost:8000`

**Production:**
```bash
npm run build
# Serve dist/ with any static file server
```

## Browser Support

- Chrome/Edge (Chromium) ✅
- Firefox ✅
- Safari ⚠️ (untested)

## Performance Tips

1. **Keep studies under 10** - Close unused studies to free memory
2. **Use keyboard shortcuts** - Faster than clicking
3. **Let prefetch work** - Smooth scrolling after ±2 slices load
4. **Adjust opacity** - Lower opacity = better MR visibility

## Troubleshooting

### High memory usage

1. Check DevTools → Memory tab
2. Should be <100MB per study
3. Close unused studies
4. Refresh page to clear cache

### Slow slice navigation

1. Wait for prefetch (±2 slices)
2. Check Network tab for failed requests
3. Reduce concurrent studies open

### Segmentation misaligned

1. Check console for dimension mismatch error
2. Verify NIfTI files have matching shapes
3. Backend should handle resampling

## Next Steps

- Read [README.md](README.md) for detailed documentation
- Read [PHASE_4_SUMMARY.md](PHASE_4_SUMMARY.md) for architecture
- Check [PHASE_4B_COMPLETE.md](PHASE_4B_COMPLETE.md) for features

## Support

- Issues: `https://github.com/your-org/hitbase-mri/issues`
- Docs: See README.md and planning docs
- Contact: Your team lead

---

**Version:** 1.0.0 (Phase 4 Complete)
**Last Updated:** 2026-01-21
