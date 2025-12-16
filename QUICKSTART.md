# Quick Start Guide - BraTS DICOM Console

## Local Development

### 1. Start the Backend (FastAPI)

```bash
# Terminal 1: Start FastAPI backend
cd api
python main.py
```

Backend runs on **http://localhost:8000**

### 2. Start the Frontend (React + Vite)

```bash
# Terminal 2: Start Vite dev server
cd frontend
npm install  # First time only
npm run dev
```

Frontend runs on **http://localhost:5173** with hot reload

### 3. Open in Browser

Navigate to **http://localhost:5173**

The frontend will proxy API calls to the backend automatically.

---

## Testing the Full Stack

1. **Patient Listing**: Switch between Training/Validation splits
2. **Patient Search**: Type patient ID in search box
3. **Patient Selection**: Click on a patient row
4. **DICOM Conversion**: Click "Convert & Open in OHIF"
5. **OHIF Viewer**: New tab opens with DICOM study

---

## Production Build (Local Testing)

### Build Frontend

```bash
cd frontend
npm run build
```

Output: `frontend/dist/`

### Copy to Backend Static Directory

```bash
# Windows
xcopy /E /I frontend\dist api\static

# Linux/Mac
cp -r frontend/dist/* api/static/
```

### Run Backend (Serves Built Frontend)

```bash
cd api
python main.py
```

Open **http://localhost:8000** (backend now serves React build)

---

## Docker Build & Run

### Build Docker Image

```bash
docker build -t brats-api .
```

### Run Container

```bash
docker run -p 8080:8080 \
  -e ORTHANC_URL=http://localhost:8042 \
  -e BRATS_BUCKET=brats-data \
  brats-api
```

Open **http://localhost:8080**

---

## GCP Cloud Run Deployment

### Prerequisites

1. Enable APIs:
   ```bash
   gcloud services enable run.googleapis.com
   gcloud services enable cloudbuild.googleapis.com
   gcloud services enable containerregistry.googleapis.com
   ```

2. Set project:
   ```bash
   gcloud config set project YOUR_PROJECT_ID
   ```

### Deploy via Cloud Build

```bash
gcloud builds submit \
  --config cloudbuild.yaml \
  --substitutions=_ORTHANC_URL=YOUR_ORTHANC_URL,_BRATS_BUCKET=YOUR_BUCKET
```

### Deploy Manually

```bash
# Build and push
docker build -t gcr.io/YOUR_PROJECT_ID/brats-api .
docker push gcr.io/YOUR_PROJECT_ID/brats-api

# Deploy to Cloud Run
gcloud run deploy brats-api \
  --image gcr.io/YOUR_PROJECT_ID/brats-api \
  --region us-central1 \
  --platform managed \
  --allow-unauthenticated \
  --memory 4Gi \
  --cpu 2 \
  --timeout 120s \
  --set-env-vars ORTHANC_URL=YOUR_ORTHANC_URL,BRATS_BUCKET=YOUR_BUCKET
```

---

## Troubleshooting

### Backend not starting
- Check Python version: `python --version` (need 3.11+)
- Install deps: `pip install -r api/requirements.txt`
- Check port 8000 not in use: `netstat -an | grep 8000`

### Frontend not loading
- Check Node version: `node --version` (need 18+)
- Delete node_modules: `rm -rf frontend/node_modules`
- Reinstall: `cd frontend && npm install`
- Check port 5173 not in use

### API calls failing (CORS errors)
- Ensure backend is running on port 8000
- Check `frontend/vite.config.ts` proxy configuration
- Verify `api/main.py` CORS middleware is enabled

### Orthanc connection errors
- Verify Orthanc is running: `curl http://localhost:8042/system`
- Check `ORTHANC_URL` environment variable
- Review backend logs: `python main.py` output

### Logo not showing
- Frontend dev: Check `frontend/public/logo.jpg` exists
- Production: Check `api/static/logo.jpg` copied to container
- Browser: Check network tab for 404 errors on `/logo.jpg`

### Build fails in Docker
- Ensure frontend builds locally first: `cd frontend && npm run build`
- Check Dockerfile multi-stage build logs
- Verify `frontend/dist/` directory created

---

## File Structure Reference

```
Hitbase-MRI/
├── frontend/          # React + TypeScript + Vite
│   ├── src/
│   ├── public/
│   ├── dist/         # Build output (after npm run build)
│   └── package.json
├── api/              # FastAPI backend
│   ├── main.py
│   ├── static/       # Serves built frontend
│   └── requirements.txt
├── Dockerfile        # Multi-stage build
├── cloudbuild.yaml   # GCP deployment
└── QUICKSTART.md     # This file
```

---

## Next Steps

1. **Add Authentication**: Implement JWT or OAuth for production
2. **Add Tests**: Write unit tests (Vitest) and e2e tests (Playwright)
3. **Performance**: Enable caching, CDN for static assets
4. **Monitoring**: Add error tracking (Sentry) and analytics
5. **Documentation**: API docs with FastAPI automatic docs (/docs)

---

## Support

- Frontend issues: Check [frontend/README.md](frontend/README.md)
- Backend issues: Check [api/README.md](api/README.md)
- PACS issues: Check [pacs-bridge/README.md](pacs-bridge/README.md)
