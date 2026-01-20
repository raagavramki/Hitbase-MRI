"""
GCS Data Handler for BraTS Dataset

Handles downloading and caching BraTS NIfTI data from Google Cloud Storage.

Supports two datasets:
1. Training data (has segmentation in same folder)
2. Validation data (segmentation in separate inference_masks/ folder)

GCS Bucket Structure:
gs://brats-data/
  training/
    BraTS-GLI-00001-000/
      BraTS-GLI-00001-000-t1n.nii.gz
      BraTS-GLI-00001-000-t1c.nii.gz
      BraTS-GLI-00001-000-t2w.nii.gz
      BraTS-GLI-00001-000-t2f.nii.gz
      BraTS-GLI-00001-000-seg.nii.gz  ✓ Has segmentation
  validation/
    BraTS-GLI-00002-000/
      BraTS-GLI-00002-000-t1n.nii.gz
      BraTS-GLI-00002-000-t1c.nii.gz
      BraTS-GLI-00002-000-t2w.nii.gz
      BraTS-GLI-00002-000-t2f.nii.gz  ✗ No segmentation here
  inference_masks/
    BraTS-GLI-00002-000-seg.nii.gz  ✓ Validation segmentations
  model_weights/
    best_model.pth  ✓ Uploaded checkpoints
    last_model.pth
"""

import os
from pathlib import Path
from typing import Optional, Dict, Any
import logging
import requests

# Try to import GCS client, but don't fail if not available (for local testing)
try:
    from google.cloud import storage
    GCS_AVAILABLE = True
except ImportError:
    GCS_AVAILABLE = False
    logging.warning("google-cloud-storage not installed. GCS features disabled.")


# ========================================================================
# GCP Environment Detection Utilities
# ========================================================================


def detect_gcp_environment() -> dict[str, Any]:
    """
    Detect if running on GCP and get metadata.

    Checks GCP metadata server to determine environment details.

    Returns:
        Dictionary with:
            - is_gcp: bool - Whether running on GCP
            - project_id: str | None - GCP project ID
            - zone: str | None - GCP zone
            - instance_name: str | None - VM instance name
            - has_local_ssd: bool - Whether local SSD is mounted
    """
    metadata = {
        "is_gcp": False,
        "project_id": None,
        "zone": None,
        "instance_name": None,
        "has_local_ssd": False,
    }

    # Check if we can reach GCP metadata server
    try:
        headers = {"Metadata-Flavor": "Google"}
        timeout = 1  # Quick timeout to avoid hanging on non-GCP systems

        # Try to get project ID
        response = requests.get(
            "http://metadata.google.internal/computeMetadata/v1/project/project-id",
            headers=headers,
            timeout=timeout,
        )

        if response.status_code == 200:
            metadata["is_gcp"] = True
            metadata["project_id"] = response.text

            # Get zone
            try:
                zone_response = requests.get(
                    "http://metadata.google.internal/computeMetadata/v1/instance/zone",
                    headers=headers,
                    timeout=timeout,
                )
                if zone_response.status_code == 200:
                    # Format: projects/PROJECT_NUMBER/zones/ZONE
                    metadata["zone"] = zone_response.text.split("/")[-1]
            except Exception:
                pass

            # Get instance name
            try:
                name_response = requests.get(
                    "http://metadata.google.internal/computeMetadata/v1/instance/name",
                    headers=headers,
                    timeout=timeout,
                )
                if name_response.status_code == 200:
                    metadata["instance_name"] = name_response.text
            except Exception:
                pass

    except Exception:
        # Not on GCP or metadata server unreachable
        pass

    # Check for local SSD mount
    metadata["has_local_ssd"] = os.path.exists("/mnt/disks/ssd0")

    return metadata


def get_optimal_cache_dir() -> str:
    """
    Get best cache directory for current environment.

    Prioritizes:
    1. GCP VM with local SSD: /mnt/disks/ssd0/gcs_cache (fastest)
    2. Vertex AI with GCS mount: /gcs/cache
    3. Fallback: /tmp/gcs_cache

    Returns:
        Path to optimal cache directory
    """
    # Check for local SSD on GCP VM (fastest option)
    if os.path.exists("/mnt/disks/ssd0"):
        cache_dir = "/mnt/disks/ssd0/gcs_cache"
        os.makedirs(cache_dir, exist_ok=True)
        logging.info(f"Using local SSD for cache: {cache_dir}")
        return cache_dir

    # Check for Vertex AI GCS mount
    if os.path.exists("/gcs") and os.access("/gcs", os.W_OK):
        cache_dir = "/gcs/cache"
        os.makedirs(cache_dir, exist_ok=True)
        logging.info(f"Using Vertex AI GCS mount for cache: {cache_dir}")
        return cache_dir

    # Fallback to /tmp
    cache_dir = "/tmp/gcs_cache"
    os.makedirs(cache_dir, exist_ok=True)
    return cache_dir


# ========================================================================
# GCS Data Handler Class
# ========================================================================


class GCSDataHandler:
    """Handle BraTS data from GCS bucket with local caching"""
    
    def __init__(
        self, 
        bucket_name: str,
        train_prefix: str = "training/",
        val_prefix: str = "validation/",
        val_masks_prefix: str = "inference_masks/",
        cache_dir: str = "/tmp/gcs_cache"
    ):
        """
        Initialize GCS data handler.
        
        Args:
            bucket_name: GCS bucket name (e.g., "brats-data")
            train_prefix: Prefix for training data in bucket
            val_prefix: Prefix for validation data in bucket
            val_masks_prefix: Prefix for validation segmentation masks
            cache_dir: Local directory for caching downloaded files
        """
        self.bucket_name = bucket_name
        self.train_prefix = train_prefix.rstrip('/') + '/'
        self.val_prefix = val_prefix.rstrip('/') + '/'
        self.val_masks_prefix = val_masks_prefix.rstrip('/') + '/'
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize GCS client if available
        if GCS_AVAILABLE:
            try:
                self.client = storage.Client()
                self.bucket = self.client.bucket(bucket_name)
                logging.info(f"✓ Connected to GCS bucket: {bucket_name}")
            except Exception as e:
                logging.error(f"✗ Failed to connect to GCS: {e}")
                self.client = None
                self.bucket = None
        else:
            self.client = None
            self.bucket = None
            logging.warning("GCS client not available - will use local fallback if configured")
    
    def list_patients(self, dataset: str = "training") -> list[str]:
        """
        List all patient IDs in specified dataset.
        
        Args:
            dataset: "training" or "validation"
            
        Returns:
            List of patient IDs (e.g., ["BraTS-GLI-00001-000", ...])
        """
        if not self.bucket:
            logging.warning("GCS not available, returning empty list")
            return []
        
        prefix = self.train_prefix if dataset == "training" else self.val_prefix
        
        # List all blobs with prefix
        blobs = self.bucket.list_blobs(prefix=prefix, delimiter='/')
        
        # Extract unique patient directories
        patient_ids = set()
        for blob in blobs:
            # Blob name format: "training/BraTS-GLI-00001-000/BraTS-GLI-00001-000-t1n.nii.gz"
            parts = blob.name.split('/')
            if len(parts) >= 3 and parts[1].startswith("BraTS"):
                patient_ids.add(parts[1])
        
        # Also check prefixes (directories)
        for prefix_obj in blobs.prefixes:
            # Format: "training/BraTS-GLI-00001-000/"
            patient_id = prefix_obj.rstrip('/').split('/')[-1]
            if patient_id.startswith("BraTS"):
                patient_ids.add(patient_id)
        
        return sorted(list(patient_ids))
    
    def is_patient_cached(self, patient_id: str, dataset: str = "training") -> bool:
        """
        Check if patient data is already cached locally.
        
        Args:
            patient_id: Patient identifier
            dataset: "training" or "validation"
            
        Returns:
            True if all required files are cached
        """
        patient_cache_dir = self.cache_dir / dataset / patient_id
        if not patient_cache_dir.exists():
            return False
        
        # Check for required modalities
        required_files = [
            f"{patient_id}-t1n.nii.gz",
            f"{patient_id}-t1c.nii.gz",
            f"{patient_id}-t2w.nii.gz",
            f"{patient_id}-t2f.nii.gz",
        ]
        
        for filename in required_files:
            if not (patient_cache_dir / filename).exists():
                return False
        
        return True
    
    def download_patient(
        self, 
        patient_id: str, 
        dataset: str = "training",
        force_refresh: bool = False
    ) -> tuple[Path, bool]:
        """
        Download patient NIfTI files from GCS to local cache.
        
        Args:
            patient_id: Patient identifier
            dataset: "training" or "validation"
            force_refresh: If True, re-download even if cached
            
        Returns:
            Tuple of (local_patient_directory, has_segmentation)
        """
        # Check cache first
        patient_cache_dir = self.cache_dir / dataset / patient_id
        
        if not force_refresh and self.is_patient_cached(patient_id, dataset):
            logging.info(f"✓ Patient {patient_id} found in cache")
            # Check if segmentation exists
            seg_path = patient_cache_dir / f"{patient_id}-seg.nii.gz"
            has_seg = seg_path.exists()
            return patient_cache_dir, has_seg
        
        # Download from GCS
        if not self.bucket:
            raise RuntimeError("GCS not available for download")
        
        logging.info(f"Downloading patient {patient_id} from GCS ({dataset})...")
        
        # Create cache directory
        patient_cache_dir.mkdir(parents=True, exist_ok=True)
        
        # Determine GCS prefix
        prefix = self.train_prefix if dataset == "training" else self.val_prefix
        patient_prefix = f"{prefix}{patient_id}/"
        
        # Download all files for this patient
        blobs = self.bucket.list_blobs(prefix=patient_prefix)
        downloaded_files = []
        
        for blob in blobs:
            filename = blob.name.split('/')[-1]
            if filename and filename.endswith('.nii.gz'):
                local_path = patient_cache_dir / filename
                blob.download_to_filename(str(local_path))
                downloaded_files.append(filename)
                logging.debug(f"  ↓ {filename}")
        
        if not downloaded_files:
            raise FileNotFoundError(
                f"No NIfTI files found for patient {patient_id} in {dataset} dataset"
            )
        
        # Check if segmentation was downloaded (training data only)
        seg_filename = f"{patient_id}-seg.nii.gz"
        has_seg = seg_filename in downloaded_files
        
        logging.info(
            f"✓ Downloaded {len(downloaded_files)} files for {patient_id} "
            f"(segmentation: {has_seg})"
        )
        
        return patient_cache_dir, has_seg
    
    def get_segmentation_path(
        self, 
        patient_id: str, 
        dataset: str = "training",
        download_if_missing: bool = True
    ) -> Optional[Path]:
        """
        Get segmentation file path for a patient.
        
        For training data: segmentation is in the same folder
        For validation data: segmentation is in inference_masks/ folder
        
        Args:
            patient_id: Patient identifier
            dataset: "training" or "validation"
            download_if_missing: If True, download from GCS if not cached
            
        Returns:
            Path to segmentation file, or None if not available
        """
        if dataset == "training":
            # Training data: segmentation in same folder
            patient_cache_dir = self.cache_dir / dataset / patient_id
            seg_path = patient_cache_dir / f"{patient_id}-seg.nii.gz"
            
            if seg_path.exists():
                return seg_path
            elif download_if_missing:
                # Try to download patient data (will include segmentation)
                self.download_patient(patient_id, dataset)
                if seg_path.exists():
                    return seg_path
        # validation branch inside get_segmentation_path()

        else:  # validation
            masks_cache_dir = self.cache_dir / "inference_masks"
            masks_cache_dir.mkdir(parents=True, exist_ok=True)

            # Local name always uses "-seg"
            seg_filename_dash = f"{patient_id}-seg.nii.gz"
            local_seg_path = masks_cache_dir / seg_filename_dash

            # 1) Already cached locally?
            if local_seg_path.exists():
                logging.debug(f"✓ Validation segmentation found in cache: {seg_filename_dash}")
                return local_seg_path

            # 2) Try to download from GCS
            if download_if_missing and self.bucket:
                # Remote candidates: "-seg" and "_seg"
                remote_candidates = [
                    f"{self.val_masks_prefix}{patient_id}-seg.nii.gz",
                    f"{self.val_masks_prefix}{patient_id}_seg.nii.gz",
                ]

                for gcs_seg_path in remote_candidates:
                    blob = self.bucket.blob(gcs_seg_path)
                    if blob.exists():
                        logging.info(f"Downloading validation segmentation: {gcs_seg_path}")
                        blob.download_to_filename(str(local_seg_path))
                        return local_seg_path

                logging.warning(
                    f"Validation segmentation not found for {patient_id} in any known path "
                    f"under prefix '{self.val_masks_prefix}'"
                )

            return None
    
    def get_patient_info(self, patient_id: str, dataset: str = "training") -> Dict:
        """
        Get information about a patient.
        
        Args:
            patient_id: Patient identifier
            dataset: "training" or "validation"
            
        Returns:
            Dictionary with patient information
        """
        patient_cache_dir = self.cache_dir / dataset / patient_id
        
        # Check for modalities
        modalities = {}
        for modality in ["t1n", "t1c", "t2w", "t2f"]:
            filename = f"{patient_id}-{modality}.nii.gz"
            filepath = patient_cache_dir / filename
            modalities[modality] = filepath.exists()
        
        # Check for segmentation
        seg_path = self.get_segmentation_path(patient_id, dataset, download_if_missing=False)
        has_seg = seg_path is not None and seg_path.exists()
        
        return {
            "patient_id": patient_id,
            "dataset": dataset,
            "cached": self.is_patient_cached(patient_id, dataset),
            "has_segmentation": has_seg,
            "modalities": modalities,
            "local_path": patient_cache_dir if patient_cache_dir.exists() else None,
            "segmentation_path": seg_path
        }
    
    def clear_cache(self, patient_id: Optional[str] = None, dataset: Optional[str] = None):
        """
        Clear cached data.
        
        Args:
            patient_id: If specified, clear only this patient's cache
            dataset: If specified, clear only this dataset
        """
        import shutil
        
        if patient_id and dataset:
            # Clear specific patient
            patient_cache_dir = self.cache_dir / dataset / patient_id
            if patient_cache_dir.exists():
                shutil.rmtree(patient_cache_dir)
                logging.info(f"✓ Cleared cache for {patient_id} ({dataset})")
        
        elif dataset:
            # Clear entire dataset
            dataset_cache_dir = self.cache_dir / dataset
            if dataset_cache_dir.exists():
                shutil.rmtree(dataset_cache_dir)
                logging.info(f"✓ Cleared cache for {dataset} dataset")
        
        else:
            # Clear entire cache
            if self.cache_dir.exists():
                shutil.rmtree(self.cache_dir)
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                logging.info("✓ Cleared entire GCS cache")
    
    def get_cache_stats(self) -> dict[str, Any]:
        """Get statistics about cached data"""
        stats = {
            "cache_dir": str(self.cache_dir),
            "total_size_mb": 0,
            "datasets": {}
        }

        for dataset in ["training", "validation"]:
            dataset_dir = self.cache_dir / dataset
            if dataset_dir.exists():
                patients = [d.name for d in dataset_dir.iterdir() if d.is_dir()]

                # Calculate size
                size_bytes = sum(
                    f.stat().st_size
                    for f in dataset_dir.rglob('*')
                    if f.is_file()
                )
                size_mb = size_bytes / (1024 * 1024)

                stats["datasets"][dataset] = {
                    "patient_count": len(patients),
                    "size_mb": round(size_mb, 2),
                    "patients": patients
                }
                stats["total_size_mb"] += size_mb

        # Add inference masks stats
        masks_dir = self.cache_dir / "inference_masks"
        if masks_dir.exists():
            mask_files = list(masks_dir.glob("*.nii.gz"))
            size_bytes = sum(f.stat().st_size for f in mask_files)
            size_mb = size_bytes / (1024 * 1024)

            stats["datasets"]["inference_masks"] = {
                "file_count": len(mask_files),
                "size_mb": round(size_mb, 2)
            }
            stats["total_size_mb"] += size_mb

        stats["total_size_mb"] = round(stats["total_size_mb"], 2)

        return stats

    # ========================================================================
    # Upload Methods (for checkpoints, inference masks, etc.)
    # ========================================================================

    def upload_file(
        self,
        local_path: str | Path,
        gcs_path: str,
        overwrite: bool = True,
    ) -> str:
        """
        Upload a single file to GCS bucket.

        Args:
            local_path: Local file path to upload
            gcs_path: Destination path in bucket (e.g., "model_weights/best_model.pth")
            overwrite: If False, skip if blob exists

        Returns:
            GCS URI (gs://bucket/path)

        Raises:
            RuntimeError: If GCS not available or upload fails
        """
        if not self.bucket:
            raise RuntimeError("GCS not available for upload")

        local_path = Path(local_path)
        if not local_path.exists():
            raise FileNotFoundError(f"Local file not found: {local_path}")

        # Create blob
        blob = self.bucket.blob(gcs_path)

        # Check if exists
        if not overwrite and blob.exists():
            logging.info(f"Blob already exists, skipping: {gcs_path}")
            return f"gs://{self.bucket_name}/{gcs_path}"

        # Upload
        logging.info(f"Uploading {local_path.name} to gs://{self.bucket_name}/{gcs_path}")
        blob.upload_from_filename(str(local_path))

        gcs_uri = f"gs://{self.bucket_name}/{gcs_path}"
        logging.info(f"✓ Upload complete: {gcs_uri}")
        return gcs_uri

    def upload_directory(
        self,
        local_dir: str | Path,
        gcs_prefix: str,
        pattern: str = "*",
    ) -> list[str]:
        """
        Upload directory contents to GCS bucket.

        Args:
            local_dir: Local directory to upload
            gcs_prefix: Destination prefix in bucket (e.g., "inference_masks/")
            pattern: Glob pattern for filtering files (default: "*")

        Returns:
            List of uploaded GCS URIs

        Raises:
            RuntimeError: If GCS not available
        """
        if not self.bucket:
            raise RuntimeError("GCS not available for upload")

        local_dir = Path(local_dir)
        if not local_dir.exists():
            raise FileNotFoundError(f"Local directory not found: {local_dir}")

        # Ensure prefix ends with /
        gcs_prefix = gcs_prefix.rstrip('/') + '/'

        # Find all matching files
        files = list(local_dir.glob(pattern))
        if not files:
            logging.warning(f"No files matching '{pattern}' in {local_dir}")
            return []

        uploaded_uris = []
        logging.info(f"Uploading {len(files)} files to gs://{self.bucket_name}/{gcs_prefix}")

        for file_path in files:
            if file_path.is_file():
                gcs_path = f"{gcs_prefix}{file_path.name}"
                try:
                    uri = self.upload_file(file_path, gcs_path, overwrite=True)
                    uploaded_uris.append(uri)
                except Exception as e:
                    logging.error(f"Failed to upload {file_path.name}: {e}")

        logging.info(f"✓ Uploaded {len(uploaded_uris)}/{len(files)} files")
        return uploaded_uris

    def download_checkpoint(
        self,
        checkpoint_name: str,
        local_dir: str,
    ) -> Path:
        """
        Download checkpoint from model_weights/ prefix.

        Args:
            checkpoint_name: Checkpoint filename (e.g., "best_model.pth")
            local_dir: Local directory to save to

        Returns:
            Path to downloaded checkpoint

        Raises:
            RuntimeError: If GCS not available
            FileNotFoundError: If checkpoint doesn't exist in GCS
        """
        if not self.bucket:
            raise RuntimeError("GCS not available for download")

        # Construct GCS path
        gcs_path = f"model_weights/{checkpoint_name}"
        blob = self.bucket.blob(gcs_path)

        if not blob.exists():
            raise FileNotFoundError(
                f"Checkpoint not found: gs://{self.bucket_name}/{gcs_path}"
            )

        # Create local directory
        local_dir = Path(local_dir)
        local_dir.mkdir(parents=True, exist_ok=True)

        # Download
        local_path = local_dir / checkpoint_name
        logging.info(f"Downloading checkpoint from GCS: {gcs_path}")
        blob.download_to_filename(str(local_path))
        logging.info(f"✓ Downloaded to: {local_path}")

        return local_path

    def download_all_subjects(
        self,
        dataset: str = "training",
        patient_ids: list[str] | None = None,
        show_progress: bool = True,
    ) -> list[Path]:
        """
        Batch download multiple subjects with progress tracking.

        Optimized for GCP VMs with parallel downloads for faster prefetching.

        Args:
            dataset: "training" or "validation"
            patient_ids: List of patient IDs to download (None = all)
            show_progress: Show tqdm progress bar

        Returns:
            List of local patient directories
        """
        # Get patient IDs if not provided
        if patient_ids is None:
            patient_ids = self.list_patients(dataset)

        if not patient_ids:
            logging.warning(f"No patients found in {dataset} dataset")
            return []

        logging.info(f"Downloading {len(patient_ids)} subjects from {dataset}...")

        # Use parallel downloads for speed on GCP
        from concurrent.futures import ThreadPoolExecutor, as_completed

        results = []
        max_workers = 8  # Parallel downloads for GCS bandwidth

        if show_progress:
            try:
                from tqdm import tqdm
                use_tqdm = True
            except ImportError:
                use_tqdm = False
                logging.info("tqdm not available, progress bar disabled")
        else:
            use_tqdm = False

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all download tasks
            futures = {
                executor.submit(self.download_patient, pid, dataset, False): pid
                for pid in patient_ids
            }

            # Collect results with progress bar
            iterator = as_completed(futures)
            if use_tqdm:
                iterator = tqdm(iterator, total=len(futures), desc="Downloading")

            for future in iterator:
                try:
                    path, _ = future.result()
                    results.append(path)
                except Exception as e:
                    patient_id = futures[future]
                    logging.error(f"Failed to download {patient_id}: {e}")

        logging.info(f"✓ Downloaded {len(results)}/{len(patient_ids)} subjects")
        return results


# Convenience function for creating handler from environment variables
def create_gcs_handler_from_env() -> GCSDataHandler:
    """Create GCS handler from environment variables"""
    return GCSDataHandler(
        bucket_name=os.getenv("BRATS_BUCKET", "brats-data"),
        train_prefix=os.getenv("BRATS_TRAIN_PREFIX", "training/"),
        val_prefix=os.getenv("BRATS_VAL_PREFIX", "validation/"),
        val_masks_prefix=os.getenv("BRATS_VAL_MASKS_PREFIX", "inference_masks/"),
        cache_dir=os.getenv("GCS_CACHE_DIR", "/tmp/gcs_cache")
    )