"""
Metrics Module for BraTS 2024 Brain Tumor Segmentation

This module contains metrics calculation utilities for medical image segmentation:
- MetricsCalculator: Unified interface for Dice and Hausdorff metrics
- Post-processing utilities for segmentation predictions

Extracted from utils.py as part of the refactoring to improve modularity.
"""

from typing import Any
import numpy as np
import torch
from monai.metrics import DiceMetric, HausdorffDistanceMetric
from monai.transforms import AsDiscrete
from monai.data import decollate_batch


class MetricsCalculator:
    """
    Calculate segmentation metrics for BraTS evaluation.

    BraTS uses Dice Score and Hausdorff Distance (95th percentile) for evaluation.
    This class provides a unified interface for computing these metrics.
    """

    def __init__(
        self,
        include_background: bool = False,
        reduction: str = "mean",
        get_not_nans: bool = True,
    ):
        """
        Initialize the metrics calculator.

        Args:
            include_background: Whether to include background class
            reduction: How to reduce across classes ('mean', 'sum', 'none')
            get_not_nans: Whether to return only non-NaN values
        """
        self.dice_metric = DiceMetric(
            include_background=include_background,
            reduction=reduction,
            get_not_nans=get_not_nans,
        )

        # Hausdorff distance for additional evaluation
        # Note: This is computationally expensive, use sparingly
        self.hausdorff_metric = HausdorffDistanceMetric(
            include_background=include_background,
            reduction=reduction,
            get_not_nans=get_not_nans,
            percentile=95.0,  # BraTS uses 95th percentile
        )

        # Post-processing transforms
        self.post_pred = AsDiscrete(argmax=True, to_onehot=5)
        self.post_label = AsDiscrete(to_onehot=5)

    def __call__(
        self,
        predictions: torch.Tensor,
        targets: torch.Tensor,
        compute_hausdorff: bool = False,
    ) -> dict[str, float]:
        """
        Compute metrics for predictions.

        Args:
            predictions: Model predictions (B, C, D, H, W) - logits or probabilities
            targets: Ground truth labels (B, 1, D, H, W) or (B, C, D, H, W)
            compute_hausdorff: Whether to compute Hausdorff distance (slow)

        Returns:
            Dictionary with metric values
        """
        # Post-process predictions and targets
        predictions_processed = [
            self.post_pred(p) for p in decollate_batch(predictions)
        ]
        targets_processed = [
            self.post_label(t) for t in decollate_batch(targets)
        ]

        # Update Dice metric
        self.dice_metric(y_pred=predictions_processed, y=targets_processed)

        # .aggregate() now returns (metric_tensor, not_nans_tensor)
        dice_result = self.dice_metric.aggregate()
        dice_tensor = (
            dice_result[0] if isinstance(dice_result, tuple) else dice_result
        )

        # We get a vector (per class); take mean over classes
        dice_score = dice_tensor.mean().item()

        metrics = {"dice": dice_score}

        if compute_hausdorff:
            # Update Hausdorff metric
            self.hausdorff_metric(
                y_pred=predictions_processed, y=targets_processed
            )

            hausdorff_result = self.hausdorff_metric.aggregate()
            hausdorff_tensor = (
                hausdorff_result[0]
                if isinstance(hausdorff_result, tuple)
                else hausdorff_result
            )
            hausdorff_score = hausdorff_tensor.mean().item()
            metrics["hausdorff95"] = hausdorff_score

        return metrics

    def reset(self) -> None:
        """Reset metric accumulators."""
        self.dice_metric.reset()
        self.hausdorff_metric.reset()


# BraTS 2024 GLI label values (post-treatment glioma).
# Older BraTS releases (2021 and earlier) used 4 for enhancing tumour; in 2024, 4 is the
# resection cavity and enhancing tissue is 3.
LABEL_NETC = 1  # non-enhancing tumour core
LABEL_SNFH = 2  # surrounding non-enhancing FLAIR hyperintensity
LABEL_ET = 3    # enhancing tissue
LABEL_RC = 4    # resection cavity


def post_process_predictions(
    predictions: np.ndarray,
    min_et_voxels: int = 200,
    et_label: int = LABEL_ET,
    replacement_label: int = LABEL_NETC,
) -> np.ndarray:
    """
    Post-process segmentation predictions.

    This implements the BraTS-specific post-processing:
    - Remove small Enhancing Tissue (ET) regions that are likely false positives
    - If the ET region is too small, relabel it as non-enhancing tumour core (NETC)

    Background on why this is needed:
    The BraTS evaluation heavily penalizes false positive ET predictions because
    some ground truth images don't have any ET label. Small ET regions are often
    false positives, so we remove them to improve the evaluation score.

    Args:
        predictions: Segmentation predictions (D, H, W) with integer labels
        min_et_voxels: Minimum number of voxels for valid ET region
        et_label: Label value of enhancing tissue (3 in BraTS 2024)
        replacement_label: Label given to an ET region below the threshold
            (NETC, 1 in BraTS 2024)

    Returns:
        Post-processed predictions
    """
    # Count ET voxels (label 3 in BraTS 2024; label 4 is the resection cavity)
    et_mask = (predictions == et_label)
    et_voxel_count = et_mask.sum()

    # If ET region is too small, replace with NETC
    if et_voxel_count > 0 and et_voxel_count < min_et_voxels:
        predictions[et_mask] = replacement_label

    return predictions


# Example usage
if __name__ == "__main__":
    """
    Test the metrics calculator.
    """
    print("Testing metrics calculator...")

    # Test metrics calculator
    metrics_calc = MetricsCalculator()
    print("✓ Created metrics calculator")

    # Test with dummy data
    pred = torch.randn(2, 5, 32, 32, 32)  # Batch of 2, 5 classes
    target = torch.randint(0, 5, (2, 1, 32, 32, 32))  # Integer labels

    metrics = metrics_calc(pred, target, compute_hausdorff=False)
    print(f"✓ Computed metrics: {metrics}")

    print("\n✓ All metrics tests passed!")
