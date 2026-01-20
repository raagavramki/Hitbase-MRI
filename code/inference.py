"""
Inference Module for BraTS 2024 Brain Tumor Segmentation

This module handles prediction on new brain MRI scans:
- Loading trained models
- Processing new input data
- Running sliding window inference
- Post-processing predictions
- Saving results in NIfTI format for clinical use

The inference pipeline is optimized for accuracy rather than speed,
using overlapping sliding windows and test-time augmentation when available.
"""

import os
from pathlib import Path
from typing import Optional
import numpy as np
import torch
import nibabel as nib
from tqdm import tqdm

from monai.inferers import sliding_window_inference
from monai.data import Dataset, DataLoader
from monai.transforms import Compose

from data_handling import get_base_transforms
from models import get_model_for_inference
from metrics import post_process_predictions

import csv 

class BraTSInference:
    """
    Inference pipeline for brain tumor segmentation.
    
    This class encapsulates the complete inference workflow:
    1. Load a trained model
    2. Process input MRI scans
    3. Generate segmentation predictions
    4. Post-process and save results
    """
    
    def __init__(
        self,
        checkpoint_path: str,
        device: torch.device,
        model_name: str = "swin_unetr",
        roi_size: tuple[int, int, int] = (128, 128, 128),
        overlap: float = 0.5,
        feature_size: int = 48,
    ):
        """
        Initialize the inference pipeline.
        
        Args:
            checkpoint_path: Path to the trained model checkpoint
            device: Device to run inference on (cuda or cpu)
            model_name: Name of the model architecture
            roi_size: Size of sliding window for inference
            overlap: Overlap ratio between adjacent windows (higher = slower but more accurate)
            feature_size: Feature size used during training
        """
        self.device = device
        self.roi_size = roi_size
        self.overlap = overlap
        
        print(f"Loading model from: {checkpoint_path}")
        
        # Load the trained model
        self.model = get_model_for_inference(
            checkpoint_path=checkpoint_path,
            device=device,
            model_name=model_name,
            img_size=roi_size,
            feature_size=feature_size,
        )
        
        print("✓ Model loaded successfully")
    
    def preprocess_subject(
        self,
        subject_dict: dict[str, str],
        spacing: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ) -> dict:
        """
        Preprocess a single subject's MRI scans.
        
        This applies the same preprocessing as during training:
        - Loading NIfTI files
        - Orientation standardization
        - Resampling to consistent spacing
        - Intensity normalization
        
        Args:
            subject_dict: Dictionary with paths to T1, T1ce, T2, FLAIR scans
            spacing: Target voxel spacing
            
        Returns:
            Preprocessed data dictionary
        """
        # Create transform pipeline (same as training, but for inference)
        transform = get_base_transforms(
            spacing=None,
            roi_size=self.roi_size,
            mode="infer"
        )
        
        # Apply transforms
        processed_data = transform(subject_dict)
        
        return processed_data
    
    @torch.no_grad()
    def predict_single(
        self,
        image: torch.Tensor,
        use_tta: bool = False,
    ) -> np.ndarray:
        """
        Generate prediction for a single preprocessed image.
        
        Uses sliding window inference for robust predictions on full-resolution images.
        The sliding window approach divides the image into overlapping patches,
        runs inference on each, and combines the results.
        
        Args:
            image: Preprocessed image tensor (1, 4, D, H, W)
            use_tta: Whether to use test-time augmentation (flip averaging)
            
        Returns:
            Segmentation prediction as numpy array (D, H, W)
        """
        image = image.to(self.device)
        
        # Standard inference
        outputs = sliding_window_inference(
            inputs=image,
            roi_size=self.roi_size,
            sw_batch_size=2,
            predictor=self.model,
            overlap=self.overlap,
        )
        
        # Test-time augmentation: average predictions from flipped versions
        if use_tta:
            # Flip along different axes and average
            for axis in [2, 3, 4]:  # D, H, W axes
                flipped = torch.flip(image, dims=[axis])
                flipped_outputs = sliding_window_inference(
                    inputs=flipped,
                    roi_size=self.roi_size,
                    sw_batch_size=2,
                    predictor=self.model,
                    overlap=self.overlap,
                )
                # Flip back and average
                outputs += torch.flip(flipped_outputs, dims=[axis])
            
            outputs = outputs / 4.0  # Average over original + 3 flips
        
        # Convert probabilities to class labels
        prediction = torch.argmax(outputs, dim=1).cpu().numpy()[0]
        
        return prediction
    
    # def predict_subjects(
    #     self,
    #     subjects: list[dict[str, str]],
    #     output_dir: str,
    #     use_tta: bool = False,
    #     post_process: bool = True,
    #     spacing: tuple[float, float, float] = (1.0, 1.0, 1.0),
    #     save_all: bool = True,
    #     save_every_k: Optional[int] = None,
    #     save_first_n: Optional[int] = None,
    # ):
    #     """
    #     Run inference on multiple subjects and save results.

    #     This is the main inference function that:
    #     1. Processes each subject
    #     2. Generates predictions
    #     3. Post-processes results
    #     4. Saves as NIfTI files (controlled by save parameters)

    #     Args:
    #         subjects: List of subject dictionaries with MRI paths
    #         output_dir: Directory to save predictions
    #         use_tta: Whether to use test-time augmentation
    #         post_process: Whether to apply post-processing
    #         spacing: Target voxel spacing for preprocessing
    #         save_all: If True, save all predictions (default)
    #         save_every_k: If set, save every k-th prediction (overrides save_all)
    #         save_first_n: If set, save only first n predictions (overrides others)
    #     """
    #     os.makedirs(output_dir, exist_ok=True)

    #     print(f"\nRunning inference on {len(subjects)} subjects...")
    #     print(f"Output directory: {output_dir}")
    #     print(f"Test-time augmentation: {'Enabled' if use_tta else 'Disabled'}")
    #     print(f"Post-processing: {'Enabled' if post_process else 'Disabled'}")

    #     # Determine saving strategy
    #     if save_first_n is not None:
    #         print(f"Saving strategy: First {save_first_n} subjects only")
    #     elif save_every_k is not None:
    #         print(f"Saving strategy: Every {save_every_k}-th subject")
    #     elif save_all:
    #         print("Saving strategy: All subjects")
    #     else:
    #         print("Saving strategy: None (inference only, no saving)")
    #     print()

    #     # Process each subject
    #     for idx, subject in enumerate(tqdm(subjects, desc="Inference")):
    #         subject_id = subject.get("subject_id", "unknown")

    #         try:
    #             # Preprocess
    #             processed = self.preprocess_subject(subject, spacing=spacing)
    #             image = processed["image"].unsqueeze(0)  # Add batch dimension

    #             # Predict
    #             prediction = self.predict_single(image, use_tta=use_tta)

    #             # Post-process
    #             if post_process:
    #                 prediction = post_process_predictions(prediction)

    #             # Determine if we should save this prediction
    #             should_save = False
    #             if save_first_n is not None:
    #                 should_save = idx < save_first_n
    #             elif save_every_k is not None:
    #                 should_save = (idx % save_every_k) == 0
    #             elif save_all:
    #                 should_save = True

    #             # Save as NIfTI if required
    #             if should_save:
    #                 self.save_prediction(
    #                     prediction=prediction,
    #                     output_dir=output_dir,
    #                     subject_id=subject_id,
    #                     reference_path=subject.get("t1"),
    #                 )

    #         except Exception as e:
    #             print(f"Error processing {subject_id}: {e}")
    #             continue

    #     print(f"\n✓ Inference completed. Results saved to: {output_dir}")
    
    def predict_subjects(
        self,
        subjects: list[dict[str, str]],
        output_dir: str,
        use_tta: bool = False,
        post_process: bool = True,
        spacing: tuple[float, float, float] = (1.0, 1.0, 1.0),
        save_all: bool = True,
        save_every_k: Optional[int] = None,
        save_first_n: Optional[int] = None,
        compute_metrics: bool = False,
        metrics_csv_path: Optional[str] = None,
    ):
        """
        Run inference on multiple subjects and save results.

        This is the main inference function that:
        1. Processes each subject
        2. Generates predictions
        3. Post-processes results
        4. Saves as NIfTI files in a 'masks/' subfolder
        5. Optionally computes per-subject Dice when ground truth is available

        Args:
            subjects: List of subject dictionaries with MRI paths
            output_dir: Directory to save predictions and metrics
            use_tta: Whether to use test-time augmentation
            post_process: Whether to apply post-processing
            spacing: Target voxel spacing for preprocessing
            save_all: If True, save all predictions (default)
            save_every_k: If set, save every k-th prediction (overrides save_all)
            save_first_n: If set, save only first n predictions (overrides others)
            compute_metrics: If True, compute per-subject Dice where seg is present
            metrics_csv_path: Optional path to a CSV to append metrics to
        """
        # Main output dir
        os.makedirs(output_dir, exist_ok=True)

        # Subfolder for NIfTI masks
        masks_dir = os.path.join(output_dir, "masks")
        os.makedirs(masks_dir, exist_ok=True)

        print(f"\nRunning inference on {len(subjects)} subjects...")
        print(f"Output directory: {output_dir}")
        print(f"Masks subfolder: {masks_dir}")
        print(f"Test-time augmentation: {'Enabled' if use_tta else 'Disabled'}")
        print(f"Post-processing: {'Enabled' if post_process else 'Disabled'}")

        # Determine saving strategy
        if save_first_n is not None:
            print(f"Saving strategy: First {save_first_n} subjects only")
        elif save_every_k is not None:
            print(f"Saving strategy: Every {save_every_k}-th subject")
        elif save_all:
            print("Saving strategy: All subjects")
        else:
            print("Saving strategy: None (inference only, no saving)")
        print()

        # Set up CSV writer if metrics are requested
        csv_file = None
        csv_writer = None
        if compute_metrics and metrics_csv_path is not None:
            # Open in write mode and write header
            csv_file = open(metrics_csv_path, "w", newline="")
            csv_writer = csv.writer(csv_file)
            csv_writer.writerow(["subject_id", "mask_path", "dice"])
            print(f"Metrics CSV: {metrics_csv_path}")

        # Process each subject
        for idx, subject in enumerate(tqdm(subjects, desc="Inference")):
            subject_id = subject.get("subject_id", "unknown")

            try:
                # Preprocess
                processed = self.preprocess_subject(subject, spacing=spacing)
                image = processed["image"].unsqueeze(0)  # Add batch dimension

                # Predict
                prediction = self.predict_single(image, use_tta=use_tta)

                # Post-process
                if post_process:
                    prediction = post_process_predictions(prediction)

                # Determine if we should save this prediction
                should_save = False
                if save_first_n is not None:
                    should_save = idx < save_first_n
                elif save_every_k is not None:
                    should_save = (idx % save_every_k) == 0
                elif save_all:
                    should_save = True

                mask_path = None

                # Save as NIfTI if required
                if should_save:
                    mask_path = self.save_prediction(
                        prediction=prediction,
                        output_dir=masks_dir,
                        subject_id=subject_id,
                        reference_path=subject.get("t1"),
                    )

                # Optionally compute Dice if seg is available
                if compute_metrics:
                    seg_path = subject.get("seg")
                    if seg_path and os.path.exists(seg_path):
                        try:
                            seg_nii = nib.load(seg_path)
                            seg_data = seg_nii.get_fdata().astype(np.int16)

                            if seg_data.shape != prediction.shape:
                                print(
                                    f"[warn] Shape mismatch for {subject_id}: "
                                    f"seg {seg_data.shape} vs pred {prediction.shape}. Skipping Dice."
                                )
                                dice_score = float("nan")
                            else:
                                # BraTS: 5 classes (0..4), but infer from data to be safe
                                num_classes = int(
                                    max(
                                        np.max(prediction),
                                        np.max(seg_data),
                                    )
                                ) + 1
                                dice_score = compute_multiclass_dice(
                                    prediction=prediction,
                                    target=seg_data,
                                    num_classes=num_classes,
                                )
                        except Exception as e:
                            print(f"[warn] Failed to compute Dice for {subject_id}: {e}")
                            dice_score = float("nan")
                    else:
                        dice_score = float("nan")

                    if csv_writer is not None:
                        csv_writer.writerow(
                            [
                                subject_id,
                                mask_path if mask_path is not None else "",
                                dice_score,
                            ]
                        )

            except Exception as e:
                print(f"Error processing {subject_id}: {e}")
                continue

        if csv_file is not None:
            csv_file.close()

        print(f"\n✓ Inference completed. Masks saved to: {masks_dir}")
        if compute_metrics and metrics_csv_path is not None:
            print(f"✓ Metrics CSV saved to: {metrics_csv_path}")

    # def save_prediction(
    #     self,
    #     prediction: np.ndarray,
    #     output_dir: str,
    #     subject_id: str,
    #     reference_path: Optional[str] = None,
    # ):
    #     """
    #     Save prediction as NIfTI file.
        
    #     NIfTI is the standard format for medical imaging because:
    #     - It stores both image data and spatial metadata (affine transformation)
    #     - It's compatible with medical image viewers and PACS systems
    #     - It preserves coordinate system information
        
    #     Args:
    #         prediction: Segmentation prediction (D, H, W)
    #         output_dir: Directory to save to
    #         subject_id: Subject identifier for filename
    #         reference_path: Optional path to reference NIfTI for copying header
    #     """
    #     # Load reference NIfTI to get correct affine transformation and header
    #     if reference_path and os.path.exists(reference_path):
    #         reference_nifti = nib.load(reference_path)
    #         affine = reference_nifti.affine
    #         header = reference_nifti.header.copy()
    #     else:
    #         # Use identity affine if no reference available
    #         affine = np.eye(4)
    #         header = None
        
    #     # Create NIfTI image
    #     pred_nifti = nib.Nifti1Image(
    #         prediction.astype(np.uint8),
    #         affine=affine,
    #         header=header,
    #     )
        
    #     # Save
    #     output_path = os.path.join(output_dir, f"{subject_id}_seg.nii.gz")
    #     nib.save(pred_nifti, output_path)
    def save_prediction(
        self,
        prediction: np.ndarray,
        output_dir: str,
        subject_id: str,
        reference_path: Optional[str] = None,
    ) -> str:
        """
        Save prediction as NIfTI file and return the file path.

        Args:
            prediction: Segmentation prediction (D, H, W)
            output_dir: Directory to save to (e.g., masks subfolder)
            subject_id: Subject identifier for filename
            reference_path: Optional path to reference NIfTI for copying header

        Returns:
            Full path to the saved NIfTI file.
        """
        # Load reference NIfTI to get correct affine transformation and header
        if reference_path and os.path.exists(reference_path):
            reference_nifti = nib.load(reference_path)
            affine = reference_nifti.affine
            header = reference_nifti.header.copy()
        else:
            # Use identity affine if no reference available
            affine = np.eye(4)
            header = None

        # Create NIfTI image
        pred_nifti = nib.Nifti1Image(
            prediction.astype(np.uint8),
            affine=affine,
            header=header,
        )

        # Save
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, f"{subject_id}_seg.nii.gz")
        nib.save(pred_nifti, output_path)
        return output_path


def compute_multiclass_dice(
    prediction: np.ndarray,
    target: np.ndarray,
    num_classes: int = 5,
) -> float:
    """
    Compute multi-class Dice as the mean Dice over all foreground classes
    that appear in prediction or target.

    Args:
        prediction: (D, H, W) discrete labels
        target:     (D, H, W) discrete labels
        num_classes: total number of classes (including background)

    Returns:
        Mean Dice over classes 1..num_classes-1 (NaN if nothing present).
    """
    assert prediction.shape == target.shape, "Prediction and target must match shape"

    dices = []

    for c in range(1, num_classes):  # skip background (0)
        pred_c = (prediction == c)
        targ_c = (target == c)

        denom = pred_c.sum() + targ_c.sum()
        if denom == 0:
            # Class not present in either pred or gt => skip
            continue

        intersection = (pred_c & targ_c).sum()
        dice = (2.0 * intersection) / float(denom)
        dices.append(dice)

    if not dices:
        return float("nan")

    return float(np.mean(dices))

# def run_inference_from_checkpoint(
#     checkpoint_path: str,
#     data_dir: str,
#     output_dir: str,
#     device: Optional[torch.device] = None,
#     use_tta: bool = False,
#     batch_mode: bool = True,
# ):
#     """
#     Convenience function to run inference from a checkpoint.
    
#     This is the simplest way to run inference:
#     1. Point to a trained model checkpoint
#     2. Point to a directory with test data
#     3. Specify where to save results
    
#     Args:
#         checkpoint_path: Path to trained model
#         data_dir: Directory containing test subjects
#         output_dir: Where to save predictions
#         device: Device for inference (auto-detected if None)
#         use_tta: Whether to use test-time augmentation
#         batch_mode: Whether to process all subjects or single subject
#     """
#     # Auto-detect device
#     if device is None:
#         device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    
#     print(f"Using device: {device}")
    
#     # Create inference pipeline
#     inference = BraTSInference(
#         checkpoint_path=checkpoint_path,
#         device=device,
#     )
    
#     # Find test subjects
#     from data_handling import index_subjects
#     subjects = index_subjects(data_dir, require_seg=False)
#     test_subjects = subjects.to_dict('records')
    
#     if not test_subjects:
#         print(f"No subjects found in {data_dir}")
#         return
    
#     # Run inference
#     inference.predict_subjects(
#         subjects=test_subjects,
#         output_dir=output_dir,
#         use_tta=use_tta,
#     )

def run_inference_from_checkpoint(
    checkpoint_path: str,
    data_dir: str,
    output_dir: str,
    device: Optional[torch.device] = None,
    use_tta: bool = False,
    batch_mode: bool = True,
    use_gcs: bool = False,
    gcs_bucket: Optional[str] = None,
    gcs_data_prefix: Optional[str] = None,
    gcs_output_prefix: str = "inference_masks/",
):
    """
    Convenience function to run inference from a checkpoint.

    This is the simplest way to run inference:
    1. Point to a trained model checkpoint
    2. Point to a directory with test/val data
    3. Specify where to save results

    If segmentation labels are present (seg.nii.gz), per-subject Dice is
    computed and written to metrics.csv in the output directory.

    Supports GCS mode for cloud-based inference:
    - Downloads checkpoint from GCS if checkpoint_path starts with "gs://"
    - Prefetches data from GCS if use_gcs=True
    - Uploads results to GCS after inference

    Args:
        checkpoint_path: Path to trained model (supports gs:// URIs)
        data_dir: Directory containing test/val subjects
        output_dir: Where to save predictions + metrics
        device: Device for inference (auto-detected if None)
        use_tta: Whether to use test-time augmentation
        batch_mode: Currently unused (kept for API compatibility)
        use_gcs: Enable GCS mode
        gcs_bucket: GCS bucket name
        gcs_data_prefix: GCS prefix for input data (e.g., "validation/")
        gcs_output_prefix: GCS prefix for outputs
    """
    # Auto-detect device
    if device is None:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    print(f"Using device: {device}")

    # GCS Setup
    gcs_handler = None
    if use_gcs:
        from gcs_handle import GCSDataHandler, get_optimal_cache_dir

        gcs_handler = GCSDataHandler(
            bucket_name=gcs_bucket or "brats-data",
            cache_dir=get_optimal_cache_dir(),
        )

        # Download checkpoint if it's a GCS URI
        if checkpoint_path.startswith("gs://"):
            print(f"Downloading checkpoint from GCS: {checkpoint_path}")
            # Parse gs://bucket/path -> checkpoint_name
            checkpoint_name = checkpoint_path.split("/")[-1]
            local_checkpoint = gcs_handler.download_checkpoint(
                checkpoint_name,
                local_dir="/tmp/checkpoints"
            )
            checkpoint_path = str(local_checkpoint)

        # Prefetch data from GCS
        if gcs_data_prefix:
            print(f"Prefetching data from gs://{gcs_bucket}/{gcs_data_prefix}")
            patient_ids = gcs_handler.list_patients(gcs_data_prefix.rstrip("/"))
            gcs_handler.download_all_subjects(gcs_data_prefix.rstrip("/"), patient_ids)
            data_dir = str(Path(gcs_handler.cache_dir) / gcs_data_prefix.strip("/"))

    # Create inference pipeline
    inference = BraTSInference(
        checkpoint_path=checkpoint_path,
        device=device,
    )

    # Find subjects
    from data_handling import index_subjects
    subjects_df = index_subjects(data_dir, require_seg=False)
    test_subjects = subjects_df.to_dict("records")

    if not test_subjects:
        print(f"No subjects found in {data_dir}")
        return

    # Detect whether segmentation labels are available (val mode)
    has_labels = ("seg" in subjects_df.columns) and subjects_df["seg"].notna().any()
    if has_labels:
        print("Segmentation labels detected -> will compute per-subject Dice.")
        metrics_csv_path = os.path.join(output_dir, "metrics.csv")
    else:
        print("No segmentation labels detected -> inference only (no metrics).")
        metrics_csv_path = None

    # Run inference
    inference.predict_subjects(
        subjects=test_subjects,
        output_dir=output_dir,
        use_tta=use_tta,
        compute_metrics=has_labels,
        metrics_csv_path=metrics_csv_path,
    )

    # Upload results to GCS
    if use_gcs and gcs_handler:
        print("\nUploading results to GCS...")

        masks_dir = Path(output_dir) / "masks"
        if masks_dir.exists():
            gcs_handler.upload_directory(
                local_dir=masks_dir,
                gcs_prefix=gcs_output_prefix,
                pattern="*.nii.gz",
            )
            print(f"✓ Uploaded masks to gs://{gcs_bucket}/{gcs_output_prefix}")

        metrics_path = Path(output_dir) / "metrics.csv"
        if metrics_path.exists():
            gcs_handler.upload_file(
                metrics_path,
                f"{gcs_output_prefix}metrics.csv"
            )
            print(f"✓ Uploaded metrics to gs://{gcs_bucket}/{gcs_output_prefix}metrics.csv")

# Example usage
if __name__ == "__main__":
    """
    Example of how to use the inference module.
    """
    import argparse
    parser = argparse.ArgumentParser(description="Run inference on BraTS data")
    parser.add_argument("--checkpoint", required=True, help="Path to model checkpoint (supports gs:// URIs)")
    parser.add_argument("--data_dir", required=True, help="Directory with test data")
    parser.add_argument("--output_dir", required=True, help="Where to save predictions")
    parser.add_argument("--use_tta", action="store_true", help="Use test-time augmentation")

    # GCS flags
    parser.add_argument("--gcp", action="store_true", help="Enable GCS mode")
    parser.add_argument("--gcs_bucket", type=str, default="brats-data", help="GCS bucket name")
    parser.add_argument("--gcs_data_prefix", type=str, help="GCS data prefix (e.g., 'validation/')")
    parser.add_argument("--gcs_output_prefix", type=str, default="inference_masks/", help="GCS output prefix")

    args = parser.parse_args()

    run_inference_from_checkpoint(
        checkpoint_path=args.checkpoint,
        data_dir=args.data_dir,
        output_dir=args.output_dir,
        use_tta=args.use_tta,
        use_gcs=args.gcp,
        gcs_bucket=args.gcs_bucket,
        gcs_data_prefix=args.gcs_data_prefix,
        gcs_output_prefix=args.gcs_output_prefix,
    )
