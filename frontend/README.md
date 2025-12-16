# BraTS DICOM Console - Frontend

Modern React + TypeScript frontend for the BraTS DICOM Viewer with Orthanc PACS integration.

## Features

- **Type-Safe**: Full TypeScript coverage ensures Orthanc database compatibility
- **Real-Time**: Stable connection to FastAPI backend with proper error handling
- **Modern UI**: Preserves the dark theme design with improved component architecture
- **Production-Ready**: Optimized build for GCP Cloud Run deployment

## Development

### Prerequisites

- Node.js 18+
- Python 3.11+ (for backend)
- Running FastAPI backend on port 8000

### Install Dependencies

```bash
npm install
```

### Development Server

```bash
npm run dev
```

This starts Vite dev server on **http://localhost:5173** with:
- Hot Module Replacement (HMR)
- API proxy to FastAPI backend (http://localhost:8000)
- Source maps for debugging

### Build for Production

```bash
npm run build
```

Outputs to `dist/` directory (ready for Docker build).

### Lint Code

```bash
npm run lint
```

## Project Structure

```
frontend/
├── src/
│   ├── components/          # React components
│   │   ├── common/          # Reusable UI components (Button, Spinner)
│   │   ├── Sidebar/         # Sidebar with dataset toggle
│   │   ├── PatientTable/    # Patient listing and search
│   │   └── StudyPanel/      # Conversion controls
│   ├── features/            # Feature-based organization
│   │   ├── patients/hooks/  # Patient data hooks
│   │   └── conversion/hooks/# Conversion logic hooks
│   ├── services/            # API client layer
│   │   └── api/             # Backend API services
│   ├── styles/              # Global CSS
│   ├── types/               # TypeScript types
│   ├── utils/               # Utilities
│   ├── App.tsx              # Root component
│   └── main.tsx             # Entry point
├── public/
│   └── logo.jpg             # Hitbase logo
├── dist/                    # Build output (gitignored)
├── package.json
├── vite.config.ts
└── tsconfig.json
```

## API Integration

The frontend communicates with FastAPI backend via:

- **GET /api/patients?split=training** - List patients
- **POST /api/request-study** - Convert and upload to Orthanc
- **GET /api/cache/{patient_id}** - Check cache status
- **DELETE /api/cache/{patient_id}** - Clear cache
- **GET /health** - Health check

All API types in `src/types/api.types.ts` match FastAPI Pydantic models exactly.

## Orthanc Database Connection

The frontend maintains stable connection to Orthanc via:

1. **Type-Safe API Calls**: TypeScript types prevent runtime errors
2. **Error Handling**: Axios interceptors catch and log all errors
3. **120s Timeout**: Supports long-running DICOM conversions
4. **Toast Notifications**: User-friendly error messages with react-hot-toast

## Environment Variables

### Development (.env.development)
```
VITE_API_BASE_URL=http://localhost:8000
```

### Production (.env.production)
```
VITE_API_BASE_URL=
```
(Empty = uses relative paths for same-origin deployment)

## Docker Build

The frontend is built as part of the multi-stage Dockerfile:

```dockerfile
# Stage 1: Build frontend
FROM node:18-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python backend serves static files
FROM python:3.11-slim
...
COPY --from=frontend-builder /app/frontend/dist ./static/
```

## Troubleshooting

### Logo not showing
- Check `frontend/public/logo.jpg` exists
- Logo is served from `/logo.jpg` (public directory)
- Fallback: Original logo at `api/static/logo.jpg`

### API calls failing
- Ensure FastAPI backend is running on port 8000
- Check Vite proxy configuration in `vite.config.ts`
- Verify CORS is enabled in FastAPI

### Build errors
- Delete `node_modules/` and run `npm install` again
- Check TypeScript errors: `npm run build`
- Ensure all imports use correct paths

## License

See main project README.
