# GCP Deployment (optional)

Consolidated from `GCP_DEPLOYMENT_GUIDE.md`, `GCP_INTEGRATION_SUMMARY.md`,
`code/DEPLOYMENT.md` and the `gcp-deploy` / `gcp-deploy-all` / `frontend` branches.

Status: the training-side GCP code is on `main`/`viewer` but there is no record of a Vertex
AI or Vizier job having run; both recorded training runs used a rented H100. The serving-side
Cloud Run deployment lives on the `gcp-deploy*` branches and is no longer hosted.

## Training on GCP

Code: `code/gcs_handle.py` (GCS download/upload, 8 parallel workers, local-SSD cache,
GCP auto-detection), `code/vertex_ai_utils.py` (Vertex AI detection, Vizier metric
reporting), `deploy/gcp/` (`Dockerfile.vertex`, `vertex_ai_config.yaml`, `deploy_to_gcp.sh`).

### GCS data source

Expected bucket layout (default bucket name `brats-data`, configurable):

```
gs://<bucket>/training/<scan_id>/<scan_id>-{t1n,t1c,t2w,t2f,seg}.nii.gz
gs://<bucket>/validation/...
gs://<bucket>/model_weights/{best,last}_model.pth
gs://<bucket>/inference_masks/
```

```bash
python code/train.py --gcp --gcs_bucket <bucket> --config aug
# On a GCP VM the environment is auto-detected:
python code/train.py --config aug
```

Environment overrides: `BRATS_BUCKET`, `GCS_CACHE_DIR`, `BRATS_TRAIN_PREFIX`,
`BRATS_VAL_PREFIX`.

### GPU VM

```bash
gcloud compute instances create brats-training-vm \
  --zone=us-central1-a --machine-type=n1-standard-8 \
  --accelerator=type=nvidia-tesla-v100,count=1 \
  --image-family=pytorch-latest-gpu --image-project=deeplearning-platform-release \
  --boot-disk-size=100GB --local-ssd=interface=NVME \
  --maintenance-policy=TERMINATE --scopes=https://www.googleapis.com/auth/cloud-platform
# add --preemptible to cut cost; after preemption, copy the last checkpoint down and resume
# (--resume_from takes a local path; it does not download gs:// URIs itself):
gsutil cp gs://<bucket>/model_weights/last_model.pth /tmp/last_model.pth
python code/train.py --gcp --resume_from /tmp/last_model.pth
# The old guide's --checkpoint_interval flag does not exist; set
# TrainingConfig.checkpoint_interval in train.py instead.
```

### Vertex AI custom job and Vizier

```bash
export PROJECT_ID=<your-project>
docker build -f deploy/gcp/Dockerfile.vertex -t gcr.io/$PROJECT_ID/brats-training:latest .
docker push gcr.io/$PROJECT_ID/brats-training:latest

gcloud ai custom-jobs create --region=us-central1 \
  --display-name=brats-training-$(date +%Y%m%d-%H%M%S) \
  --worker-pool-spec=machine-type=n1-standard-8,accelerator-type=NVIDIA_TESLA_V100,accelerator-count=1,container-image-uri=gcr.io/$PROJECT_ID/brats-training:latest

gcloud ai hp-tuning-jobs create --region=us-central1 \
  --config=deploy/gcp/vertex_ai_config.yaml --display-name=brats-hpo-$(date +%Y%m%d)
```

`deploy/gcp/deploy_to_gcp.sh` wraps project setup, bucket creation and data upload interactively.

### Inference from GCS

```bash
python code/inference.py \
  --checkpoint gs://<bucket>/model_weights/best_model.pth \
  --data_dir /tmp/validation --output_dir ./inference_output \
  --gcp --gcs_bucket <bucket> --gcs_data_prefix validation/ \
  --gcs_output_prefix inference_masks/
```

## Serving on Cloud Run (branch `gcp-deploy-all`)

Not merged. Kept for reference:

- `infra/Dockerfile.api` (FastAPI + converter + static UI, demo NIfTI baked in),
  `infra/Dockerfile.orthanc` (`jodogne/orthanc-plugins` + `orthanc.json`),
  `infra/Dockerfile.ohif` (`ohif/viewer` + `ohif-config.js`; the same OHIF v2 caveat as
  in `VIEWER_AND_PACS.md` applies).
- `api/gcs_data_handler.py`: read scans and masks from GCS with a local fallback.
- `api/static/index.html`: full single-page UI that renders GCS data.
- The branch forked from an older `main` and deletes later files (`vertex_ai_utils.py`,
  `gcs_handle.py`, the guides). Cherry-pick the `infra/` and `api/gcs_data_handler.py`
  pieces rather than merging.

Before any redeploy: Orthanc runs with `AuthenticationEnabled: false` and
`RemoteAccessAllowed: true`, which is acceptable on localhost only. Enable authentication or
put Orthanc behind an authenticated proxy before exposing it publicly, and use only data
whose licence allows hosting.
