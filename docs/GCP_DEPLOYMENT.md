# GCP files (optional, unverified)

This document describes the Google Cloud code and configuration in the repository and
states what is and is not known about it.

## Status

- **Nothing here was used for the reported results.** Both recorded training runs used a
  NVIDIA H100 server (see `HISTORY.md`).
- **Vertex AI and Vizier: no record of a completed run.** No log, job ID or output of a
  Vertex AI custom job or hyperparameter-tuning job exists in the repository.
- **GCS data loading: no record of a run either.** The code paths exist and are described
  below; they were not exercised during release preparation.
- **Cloud Run serving: cannot be verified from this repository.** Files and notes for a
  Cloud Run deployment of the API, Orthanc and OHIF are on the side branches
  `gcp-deploy`, `gcp-deploy-all`, `list` and `frontend`. Whether and for how long those
  services ran cannot be established from the repository. Service URLs in the old notes
  contain a project number that is redacted to `PROJECT_NUMBER`; none of them should be
  assumed to work.

Treat everything below as a starting point that needs testing, not as a working recipe.

## Training-side code (on `main`)

| File | What it does |
|---|---|
| `code/gcs_handle.py` | GCS download and upload, 8 parallel download workers, local cache (a local SSD at `/mnt/disks/ssd0` is used when present), detection of a GCP VM through the metadata server |
| `code/vertex_ai_utils.py` | Detects a Vertex AI job from `CLOUD_ML_JOB_ID`; prints validation Dice in the `cloudml-hypertune-metric` format for Vizier |
| `deploy/gcp/Dockerfile.vertex` | Training image with `code/train.py --gcp --vertex_ai` as entry point |
| `deploy/gcp/vertex_ai_config.yaml` | Vizier study over `learning_rate` and `batch_size` |
| `deploy/gcp/deploy_to_gcp.sh` | Interactive wrapper around `docker build`, `gcloud compute instances create`, `gcloud ai custom-jobs create`, `gcloud ai hp-tuning-jobs create` and `gsutil cp` |
| `deploy/gcp/test_gcs_integration.py` | Import and environment-detection checks for the two modules above |

### Known problems that must be fixed before use

- **The Vertex image is too old for the code.** `deploy/gcp/Dockerfile.vertex` is based on
  `pytorch/pytorch:2.1.0`. `code/requirements.txt` requires MONAI 1.5 or newer, which
  needs torch 2.4.1 or newer. The base image has to be updated and the build tested.
- **The Vizier config passed flags that never existed.** Until 2026-11-27
  `deploy/gcp/vertex_ai_config.yaml` passed `--feature_size`, `--accumulation_steps` and
  `--early_stopping_patience`, which `code/train.py` never defined, so every trial would
  have been rejected by the argument parser. They were removed; the file now tunes only
  `--learning_rate` and `--batch_size`. The corrected file has not been submitted to
  Vertex AI.
- **Environment variables are not read by training.** `BRATS_BUCKET`, `GCS_CACHE_DIR`,
  `BRATS_TRAIN_PREFIX` and `BRATS_VAL_PREFIX` appear only in
  `create_gcs_handler_from_env()` in `code/gcs_handle.py`, which nothing calls. Use the
  command-line flags below. The bucket prefixes (`training/`, `validation/`,
  `model_weights/`) are fixed in `TrainingConfig`.
- **Resuming.** `--resume_from` takes a local path and does not download `gs://` URIs.
  It restores model and optimiser state only; see "Resuming" in `TRAINING.md`.

### Flags the code accepts

Expected bucket layout (default bucket name `brats-data`):

```
gs://<bucket>/training/<scan_id>/<scan_id>-{t1n,t1c,t2w,t2f,seg}.nii.gz
gs://<bucket>/validation/...
gs://<bucket>/model_weights/{best,last}_model.pth
gs://<bucket>/inference_masks/
```

```bash
# Training: downloads the training prefix to a local cache, then trains from the cache
# and uploads checkpoints and training_history.csv to model_weights/.
python code/train.py --gcp --gcs_bucket <bucket> --config aug
#   further flags: --gcs_cache_dir, --vertex_ai, --vertex_ai_project
#   on a GCP VM, --gcp is switched on automatically

# Inference: fetches model_weights/<file name> and the data prefix from the bucket,
# uploads the masks afterwards.
python code/inference.py \
  --checkpoint gs://<bucket>/model_weights/best_model.pth \
  --data_dir /tmp/validation --output_dir ./inference_output \
  --gcp --gcs_bucket <bucket> --gcs_data_prefix validation/ \
  --gcs_output_prefix inference_masks/
```

The `gcloud` commands for creating a GPU VM, a Vertex AI custom job and a Vizier job are
in `deploy/gcp/deploy_to_gcp.sh`. They are untested in their current form. Uploading
BraTS data to a bucket is subject to the BraTS data use agreement.

## Serving on Cloud Run (side branches)

Not merged and not maintained. For reference, the branch `gcp-deploy-all` contains:

- `infra/Dockerfile.api` (FastAPI, converter and static UI), `infra/Dockerfile.orthanc`
  (`jodogne/orthanc-plugins:latest` with `orthanc.json`) and `infra/Dockerfile.ohif`
  (`ohif/viewer:latest` with `ohif-config.js`). The API image copies `api/demo_data`,
  which held BraTS-derived files and is absent from the public history, so it cannot be
  built from this repository as it stands.
- `api/gcs_data_handler.py`: reads scans and masks from GCS with a local fallback.
- `api/static/index.html`: a single-page UI that renders GCS data.

The `frontend` branch adds a separate React application and a `cloudbuild.yaml`.

These branches fork from `main` at commit `277f444` (2025-11-25). They do not contain the
fixes made in 2026: the label mapping, the mask orientation and the DICOM geometry are
wrong there (see "Corrections" in `HISTORY.md`).

Before any deployment: Orthanc is configured with `AuthenticationEnabled: false` and
`RemoteAccessAllowed: true` (`pacs-bridge/orthanc.json`), which is acceptable only
because its ports are bound to localhost. Enable authentication or put Orthanc behind an
authenticated proxy before exposing it, and host only data whose licence allows it. The
API reads the Orthanc address from the `ORTHANC_URL` environment variable
(`api/main.py`); the picker page still opens OHIF at `http://localhost:8042`.
