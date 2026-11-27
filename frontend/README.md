# Hitbase-MRI viewer (frontend)

React 18 + Vite + Tailwind + Zustand + TanStack Query. Shows axial MRI slices and a
segmentation overlay served by the FastAPI backend in `../api/` (proxied at `/api` to
port 8000). Research prototype, not validated for clinical decision-making.

From the repository root, `make setup` installs the packages and `make start` runs the
API and this viewer together. To run the frontend alone:

```bash
npm ci
npm run dev   # http://localhost:5173 (needs the API on :8000)
```

Slices arrive already oriented for display, with the letters for the four screen edges in
the `X-Slice-Orientation` response header; the viewer draws what it receives. Usage, the
orientation convention, API endpoints and limits are in
[../docs/VIEWER_AND_PACS.md](../docs/VIEWER_AND_PACS.md).
