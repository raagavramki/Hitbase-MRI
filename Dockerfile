FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
# libglib2.0-0 is often needed for image processing libs (opencv/etc) if used transitively
RUN apt-get update && apt-get install -y \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY main.py .
COPY gcs_data_handler.py ./gcs_handler.py
COPY dicom_converter.py .
COPY orthanc_client.py .

# Create static directory and copy frontend
RUN mkdir -p static
COPY index.html ./static/index.html
# If you have a logo.jpg, uncomment the next line
# COPY logo.jpg ./static/logo.jpg

# Cloud Run expects the container to listen on $PORT (default 8080)
ENV PORT=8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]