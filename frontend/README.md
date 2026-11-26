# Hitbase-MRI viewer (frontend)

React 18 + Vite + Tailwind + Zustand + TanStack Query. Shows MRI slices and segmentation
overlays served by the FastAPI backend in `../api/` (proxied at `/api` to port 8000).

```bash
npm ci
npm run dev   # http://localhost:5173 (needs the API on :8000)
```

Architecture, API endpoints and limitations: [../docs/VIEWER_AND_PACS.md](../docs/VIEWER_AND_PACS.md).
