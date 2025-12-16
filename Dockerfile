# Multi-stage build: Frontend + Backend
FROM node:18-alpine AS frontend-builder

WORKDIR /app/frontend

# Copy package files
COPY frontend/package*.json ./
RUN npm ci

# Copy frontend source and build
COPY frontend/ ./
RUN npm run build

# Python backend with built frontend
FROM python:3.11-slim

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Python deps for API + conversion
COPY api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy API code and static assets
COPY api/main.py api/dicom_converter.py api/orthanc_client.py api/gcs_data_handler.py api/reset_orthanc.py ./ 

# Copy built React frontend
COPY --from=frontend-builder /app/frontend/dist ./static/

# Keep original static files as fallback
COPY api/static/ ./static/fallback/

# Cloud Run expects the container to listen on $PORT (default 8080)
ENV PORT=8080
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
