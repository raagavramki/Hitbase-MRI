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
COPY api/main.py api/dicom_converter.py api/orthanc_client.py api/reset_orthanc.py ./ 
RUN mkdir -p static
COPY api/static/ ./static/

# Demo NIfTI data baked into the image for first deployment
COPY api/demo_data /app/demo_data

ENV PORT=8080

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]