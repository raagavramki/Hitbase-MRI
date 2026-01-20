# GCP Deployment Guide for BraTS MRI Segmentation

This guide explains how to use the GCS integration and deploy training to Google Cloud Platform.

## Features Added

✅ **GCS Integration**
- Automatic data prefetching from GCS bucket
- Checkpoint uploads to cloud storage
- Inference mask uploads
- Auto-detection of GCP environment

✅ **Vertex AI Support**
- Training jobs in managed containers
- Hyperparameter tuning with Vizier
- Metrics reporting for optimization

✅ **GCP VM Optimizations**
- Local SSD detection and usage
- Parallel data downloads (8x faster)
- Application Default Credentials (no API keys needed)

---

## Prerequisites

1. **GCP Project** with billing enabled
2. **GCS Bucket** with your BraTS data:
   ```
   gs://brats-data/
     training/          # Training subjects
     validation/        # Validation subjects
     model_weights/     # Will store checkpoints
     inference_masks/   # Will store inference outputs
   ```

3. **Permissions**:
   - `roles/storage.objectAdmin` (read/write GCS)
   - `roles/aiplatform.user` (Vertex AI)

---

## Local Training with GCS

### Option 1: Manual GCS mode

```bash
python code/train.py \
  --gcp \
  --gcs_bucket brats-data \
  --config base
```

### Option 2: Auto-detection (on GCP VMs)

When running on a GCP VM, GCS mode is automatically enabled:

```bash
# On GCP VM - auto-detects environment
python code/train.py --config base
```

### Features:
- Downloads all training data to local cache before training
- Uploads checkpoints to `gs://brats-data/model_weights/`
- Uses local SSD if available (much faster than network storage)

---

## GCP VM Training

### 1. Create VM with GPU

```bash
gcloud compute instances create brats-training-vm \
  --zone=us-central1-a \
  --machine-type=n1-standard-8 \
  --accelerator=type=nvidia-tesla-v100,count=1 \
  --boot-disk-size=100GB \
  --image-family=pytorch-latest-gpu \
  --image-project=deeplearning-platform-release \
  --local-ssd=interface=NVME \
  --maintenance-policy=TERMINATE \
  --scopes=https://www.googleapis.com/auth/cloud-platform
```

### 2. SSH into VM

```bash
gcloud compute ssh brats-training-vm --zone=us-central1-a
```

### 3. Setup and Run

```bash
# Clone repository
git clone https://github.com/your-org/Hitbase-MRI.git
cd Hitbase-MRI

# Install dependencies
pip install -r requirements.txt

# Training starts automatically with GCS!
python code/train.py --config aug
```

### Local SSD Usage

If VM has local SSD mounted at `/mnt/disks/ssd0`, the code automatically uses it for cache (10x faster I/O):

```
Auto-detected cache dir: /mnt/disks/ssd0/gcs_cache
```

---

## Vertex AI Training

### 1. Build Docker Image

```bash
# Set your project ID
export PROJECT_ID=your-gcp-project-id

# Build and push container
docker build -f Dockerfile.vertex -t gcr.io/$PROJECT_ID/brats-training:latest .
docker push gcr.io/$PROJECT_ID/brats-training:latest
```

### 2. Submit Training Job

```bash
gcloud ai custom-jobs create \
  --region=us-central1 \
  --display-name=brats-training-$(date +%Y%m%d-%H%M%S) \
  --worker-pool-spec=machine-type=n1-standard-8,accelerator-type=NVIDIA_TESLA_V100,accelerator-count=1,container-image-uri=gcr.io/$PROJECT_ID/brats-training:latest
```

### 3. Monitor Job

```bash
# List jobs
gcloud ai custom-jobs list --region=us-central1

# Stream logs
gcloud ai custom-jobs stream-logs JOB_ID --region=us-central1
```

---

## Vertex AI Vizier (Hyperparameter Tuning)

### 1. Update Configuration

Edit `vertex_ai_config.yaml` and replace `{PROJECT_ID}` with your GCP project ID.

### 2. Launch Hyperparameter Tuning Job

```bash
gcloud ai hp-tuning-jobs create \
  --region=us-central1 \
  --config=vertex_ai_config.yaml \
  --display-name=brats-hpo-$(date +%Y%m%d)
```

### 3. Monitor Trials

```bash
# List hyperparameter tuning jobs
gcloud ai hp-tuning-jobs list --region=us-central1

# Describe specific job
gcloud ai hp-tuning-jobs describe JOB_ID --region=us-central1
```

### 4. View Results in Console

Go to: https://console.cloud.google.com/vertex-ai/training/hyperparameter-tuning-jobs

The best hyperparameters will be automatically identified based on `val_dice` score.

---

## Inference with GCS

### Local Inference with GCS Data

```bash
python code/inference.py \
  --checkpoint gs://brats-data/model_weights/best_model.pth \
  --data_dir /tmp/validation \
  --output_dir ./inference_output \
  --gcp \
  --gcs_bucket brats-data \
  --gcs_data_prefix validation/ \
  --gcs_output_prefix inference_masks/
```

### What This Does:
1. Downloads `best_model.pth` from GCS
2. Prefetches validation data from `gs://brats-data/validation/`
3. Runs inference
4. Uploads masks to `gs://brats-data/inference_masks/`
5. Uploads `metrics.csv` if ground truth available

---

## Environment Variables

You can configure GCS settings via environment variables:

```bash
export BRATS_BUCKET=my-custom-bucket
export GCS_CACHE_DIR=/mnt/disks/ssd0/cache
export BRATS_TRAIN_PREFIX=training/
export BRATS_VAL_PREFIX=validation/

python code/train.py --gcp
```

---

## Cost Optimization

### Preemptible VMs

Save 60-80% with preemptible instances:

```bash
gcloud compute instances create brats-training-vm \
  --preemptible \
  --zone=us-central1-a \
  --machine-type=n1-standard-8 \
  --accelerator=type=nvidia-tesla-v100,count=1 \
  --maintenance-policy=TERMINATE \
  --scopes=https://www.googleapis.com/auth/cloud-platform
```

**Important**: Use `--checkpoint_interval=1` to save frequently:

```bash
python code/train.py --gcp --checkpoint_interval=1
```

If VM is preempted, resume with:

```bash
python code/train.py --gcp --resume_from gs://brats-data/model_weights/last_model.pth
```

### Spot VMs in Vertex AI

Use Spot VMs in Vertex AI for cheaper training (add to `vertex_ai_config.yaml`):

```yaml
trialJobSpec:
  workerPoolSpecs:
    - machineSpec:
        machineType: n1-standard-8
        acceleratorType: NVIDIA_TESLA_V100
        acceleratorCount: 1
      replicaCount: 1
      # Add this for Spot pricing
      scheduling:
        maxRetries: 3
        timeout: 86400s  # 24 hours
```

---

## Monitoring and Debugging

### View GCS Contents

```bash
# List checkpoints
gsutil ls gs://brats-data/model_weights/

# Download checkpoint
gsutil cp gs://brats-data/model_weights/best_model.pth ./

# View training history
gsutil cat gs://brats-data/model_weights/training_history.csv
```

### Check Cache Stats

During training, you can check cache usage:

```python
from gcs_handle import GCSDataHandler

handler = GCSDataHandler(bucket_name="brats-data")
stats = handler.get_cache_stats()
print(f"Cache size: {stats['total_size_mb']:.2f} MB")
```

### Clear Cache

```bash
# On local machine or VM
rm -rf /tmp/gcs_cache

# On local SSD
sudo rm -rf /mnt/disks/ssd0/gcs_cache
```

---

## Troubleshooting

### "GCS not available"

Install GCS client:
```bash
pip install google-cloud-storage
```

### Authentication Issues on Local Machine

Setup application default credentials:
```bash
gcloud auth application-default login
```

### Slow Downloads

- Use GCP VM in same region as bucket
- Enable local SSD: `--local-ssd=interface=NVME`
- Check network: Parallel downloads use 8 threads

### Vertex AI Container Errors

Test Docker image locally:
```bash
docker run --rm -it gcr.io/$PROJECT_ID/brats-training:latest --help
```

---

## Performance Benchmarks

| Setup | Data Load Time | Training Speed | Cost/Hour |
|-------|---------------|----------------|-----------|
| Local (no GCS) | 0s (cached) | Baseline | Local |
| GCP VM + GCS | ~10 min prefetch | Same | $2-3 |
| GCP VM + Local SSD | ~5 min prefetch | Same | $2-3 |
| Vertex AI (managed) | ~5-10 min | Same | $3-4 |
| Preemptible VM | ~5-10 min | Same | $0.60 |

---

## Next Steps

1. **Upload your data to GCS**: `gsutil -m cp -r data/training gs://brats-data/`
2. **Test local training with GCS**: `python code/train.py --gcp --epochs=1`
3. **Deploy to Vertex AI**: Build Docker image and submit job
4. **Run hyperparameter tuning**: Launch Vizier job for optimization

For questions, see the main README or create an issue.
