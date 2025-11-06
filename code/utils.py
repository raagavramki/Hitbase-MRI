"""
Utility Functions for BraTS 2024 Brain Tumor Segmentation

This module contains helper functions for:
- Loss functions (Dice, Cross-Entropy, combined losses)
- Metrics calculation (Dice score, Hausdorff distance)
- Post-processing (remove small regions, argmax conversion)
- Checkpointing and model saving
- Logging and visualization helpers
"""

import os
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import torch
import torch.nn as nn
from monai.losses import DiceLoss, DiceCELoss
from monai.metrics import DiceMetric, HausdorffDistanceMetric
from monai.transforms import AsDiscrete
from monai.data import decollate_batch


class CombinedLoss(nn.Module):
    """
    Combined loss function for brain tumor segmentation.
    
    This loss combines Dice Loss and Cross-Entropy Loss, which is the standard
    approach for medical image segmentation. The Dice loss directly optimizes
    the overlap metric we care about, while CE loss provides stable gradients.
    
    The combination has been shown to work better than either loss alone:
    - Dice loss: Good for class imbalance, directly optimizes overlap
    - CE loss: Provides stable gradients, handles hard negatives well
    """
    
    def __init__(
        self,
        include_background: bool = False,
        to_onehot_y: bool = True,
        softmax: bool = True,
        squared_pred: bool = True,
        lambda_dice: float = 0.5,
        lambda_ce: float = 0.5,
    ):
        """
        Initialize the combined loss.
        
        Args:
            include_background: Whether to include background class in Dice calculation
            to_onehot_y: Whether to convert target to one-hot encoding
            softmax: Whether to apply softmax to predictions
            squared_pred: Whether to square the prediction for Dice calculation
            lambda_dice: Weight for Dice loss component
            lambda_ce: Weight for Cross-Entropy loss component
        """
        super().__init__()
        self.dice_ce_loss = DiceCELoss(
            include_background=include_background,
            to_onehot_y=to_onehot_y,
            softmax=softmax,
            squared_pred=squared_pred,
            lambda_dice=lambda_dice,
            lambda_ce=lambda_ce,
        )
    
    def forward(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        """
        Compute the combined loss.
        
        Args:
            pred: Model predictions (B, C, D, H, W)
            target: Ground truth labels (B, 1, D, H, W) or (B, C, D, H, W)
            
        Returns:
            Scalar loss value
        """
        return self.dice_ce_loss(pred, target)


def create_loss_function(
    loss_type: str = "dice_ce",
    include_background: bool = False,
    **kwargs
) -> nn.Module:
    """
    Factory function to create loss functions.
    
    Args:
        loss_type: Type of loss ('dice', 'dice_ce')
        include_background: Whether to include background in loss calculation
        **kwargs: Additional loss-specific arguments
        
    Returns:
        Loss function module
    """
    if loss_type == "dice":
        return DiceLoss(
            include_background=include_background,
            to_onehot_y=True,
            softmax=True,
            squared_pred=True,
        )
    elif loss_type == "dice_ce":
        return CombinedLoss(
            include_background=include_background,
            to_onehot_y=True,
            softmax=True,
            squared_pred=True,
            lambda_dice=kwargs.get("lambda_dice", 0.5),
            lambda_ce=kwargs.get("lambda_ce", 0.5),
        )
    else:
        raise ValueError(f"Unknown loss type: {loss_type}")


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
    
    # def __call__(
    #     self,
    #     predictions: torch.Tensor,
    #     targets: torch.Tensor,
    #     compute_hausdorff: bool = False,
    # ) -> Dict[str, float]:
    #     """
    #     Compute metrics for predictions.
        
    #     Args:
    #         predictions: Model predictions (B, C, D, H, W) - logits or probabilities
    #         targets: Ground truth labels (B, 1, D, H, W) or (B, C, D, H, W)
    #         compute_hausdorff: Whether to compute Hausdorff distance (slow)
            
    #     Returns:
    #         Dictionary with metric values
    #     """
    #     # Post-process predictions and targets
    #     predictions_processed = [self.post_pred(p) for p in decollate_batch(predictions)]
    #     targets_processed = [self.post_label(t) for t in decollate_batch(targets)]
        
    #     # Compute Dice score
    #     self.dice_metric(y_pred=predictions_processed, y=targets_processed)
    #     dice_score = self.dice_metric.aggregate().item()
        
    #     metrics = {"dice": dice_score}
        
    #     # Optionally compute Hausdorff distance
    #     if compute_hausdorff:
    #         self.hausdorff_metric(y_pred=predictions_processed, y=targets_processed)
    #         hausdorff = self.hausdorff_metric.aggregate().item()
    #         metrics["hausdorff95"] = hausdorff
        
    #     return metrics
    
    def __call__(
        self,
        predictions: torch.Tensor,
        targets: torch.Tensor,
        compute_hausdorff: bool = False,
    ) -> Dict[str, float]:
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
        predictions_processed = [self.post_pred(p) for p in decollate_batch(predictions)]
        targets_processed = [self.post_label(t) for t in decollate_batch(targets)]

        # Update Dice metric
        self.dice_metric(y_pred=predictions_processed, y=targets_processed)

        # .aggregate() now returns (metric_tensor, not_nans_tensor)
        dice_result = self.dice_metric.aggregate()
        dice_tensor = dice_result[0] if isinstance(dice_result, tuple) else dice_result

        # We get a vector (per class); take mean over classes
        dice_score = dice_tensor.mean().item()

        metrics = {"dice": dice_score}

        if compute_hausdorff:
            # Update Hausdorff metric
            self.hausdorff_metric(y_pred=predictions_processed, y=targets_processed)

            hausdorff_result = self.hausdorff_metric.aggregate()
            hausdorff_tensor = (
                hausdorff_result[0] if isinstance(hausdorff_result, tuple) else hausdorff_result
            )
            hausdorff_score = hausdorff_tensor.mean().item()
            metrics["hausdorff95"] = hausdorff_score

        return metrics

    def reset(self):
        """Reset metric accumulators."""
        self.dice_metric.reset()
        self.hausdorff_metric.reset()


def post_process_predictions(
    predictions: np.ndarray,
    min_et_voxels: int = 200,
) -> np.ndarray:
    """
    Post-process segmentation predictions.
    
    This implements the BraTS-specific post-processing:
    - Remove small Enhancing Tumor (ET) regions that are likely false positives
    - If ET region is too small, replace with Necrotic Core (NCR)
    
    Background on why this is needed:
    The BraTS evaluation heavily penalizes false positive ET predictions because
    some ground truth images don't have any ET label. Small ET regions are often
    false positives, so we remove them to improve the evaluation score.
    
    Args:
        predictions: Segmentation predictions (D, H, W) with integer labels
        min_et_voxels: Minimum number of voxels for valid ET region
        
    Returns:
        Post-processed predictions
    """
    # Count ET voxels (label 4 in BraTS)
    et_mask = (predictions == 4)
    et_voxel_count = et_mask.sum()
    
    # If ET region is too small, replace with NCR (label 1)
    if et_voxel_count > 0 and et_voxel_count < min_et_voxels:
        predictions[et_mask] = 1  # Convert ET to NCR
    
    return predictions


def save_checkpoint(
    model: nn.Module,
    optimizer: torch.optim.Optimizer,
    epoch: int,
    metrics: Dict[str, float],
    save_dir: str,
    filename: Optional[str] = None,
    is_best: bool = False,
) -> str:
    """
    Save a model checkpoint.
    
    This saves the complete training state including:
    - Model weights
    - Optimizer state (for resuming training)
    - Current epoch
    - Training metrics
    
    Args:
        model: The model to save
        optimizer: The optimizer to save
        epoch: Current epoch number
        metrics: Dictionary of current metrics
        save_dir: Directory to save checkpoint
        filename: Optional custom filename
        is_best: Whether this is the best model so far
        
    Returns:
        Path to the saved checkpoint
    """
    os.makedirs(save_dir, exist_ok=True)
    
    # Create checkpoint dictionary
    checkpoint = {
        "epoch": epoch,
        "model_state_dict": model.state_dict(),
        "optimizer_state_dict": optimizer.state_dict(),
        "metrics": metrics,
    }
    
    # Determine filename
    if filename is None:
        filename = f"checkpoint_epoch{epoch:03d}.pth"
    
    checkpoint_path = os.path.join(save_dir, filename)
    
    # Save checkpoint
    torch.save(checkpoint, checkpoint_path)
    print(f"Saved checkpoint: {checkpoint_path}")
    
    # Save as best model if applicable
    if is_best:
        best_path = os.path.join(save_dir, "best_model.pth")
        torch.save(checkpoint, best_path)
        print(f"Saved as best model: {best_path}")
    
    return checkpoint_path


def load_checkpoint(
    checkpoint_path: str,
    model: nn.Module,
    optimizer: Optional[torch.optim.Optimizer] = None,
    device: torch.device = torch.device("cpu"),
) -> Dict[str, Any]:
    """
    Load a checkpoint and restore training state.
    
    Args:
        checkpoint_path: Path to the checkpoint file
        model: Model to load weights into
        optimizer: Optional optimizer to load state into
        device: Device to load checkpoint to
        
    Returns:
        Dictionary with checkpoint metadata
    """
    print(f"Loading checkpoint: {checkpoint_path}")
    
    checkpoint = torch.load(checkpoint_path, map_location=device)
    
    # Load model weights
    model.load_state_dict(checkpoint["model_state_dict"])
    
    # Load optimizer state if provided
    if optimizer is not None and "optimizer_state_dict" in checkpoint:
        optimizer.load_state_dict(checkpoint["optimizer_state_dict"])
    
    print(f"Loaded checkpoint from epoch {checkpoint['epoch']}")
    if "metrics" in checkpoint:
        print(f"Metrics: {checkpoint['metrics']}")
    
    return checkpoint


def save_metrics_to_json(
    metrics: Dict[str, Any],
    save_path: str,
    indent: int = 2,
):
    """
    Save metrics to a JSON file for easy reading and analysis.
    
    Args:
        metrics: Dictionary of metrics to save
        save_path: Path to save JSON file
        indent: Indentation level for pretty printing
    """
    # Convert numpy types to Python types for JSON serialization
    def convert_to_serializable(obj):
        if isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, torch.Tensor):
            return obj.cpu().numpy().tolist()
        return obj
    
    # Convert all values
    serializable_metrics = {
        k: convert_to_serializable(v) for k, v in metrics.items()
    }
    
    # Save to file
    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    with open(save_path, 'w') as f:
        json.dump(serializable_metrics, f, indent=indent)
    
    print(f"Saved metrics to: {save_path}")


def get_lr(optimizer: torch.optim.Optimizer) -> float:
    """
    Get the current learning rate from an optimizer.
    
    Args:
        optimizer: PyTorch optimizer
        
    Returns:
        Current learning rate
    """
    for param_group in optimizer.param_groups:
        return param_group['lr']
    return 0.0


def format_time(seconds: float) -> str:
    """
    Format seconds into a readable time string.
    
    Args:
        seconds: Time in seconds
        
    Returns:
        Formatted time string (e.g., "1h 23m 45s")
    """
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    
    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    elif minutes > 0:
        return f"{minutes}m {secs}s"
    else:
        return f"{secs}s"


def compute_class_weights(
    data_loader: torch.utils.data.DataLoader,
    num_classes: int = 5,
    device: torch.device = torch.device("cpu"),
) -> torch.Tensor:
    """
    Compute class weights for handling class imbalance.
    
    This is useful if you want to weight the loss function to account for
    the fact that some tumor regions (like ET) are much rarer than others.
    
    Args:
        data_loader: Data loader to compute statistics from
        num_classes: Number of classes
        device: Device to put weights on
        
    Returns:
        Tensor of class weights
    """
    print("Computing class weights from dataset...")
    
    class_counts = torch.zeros(num_classes)
    
    for batch in data_loader:
        labels = batch["seg"]
        for c in range(num_classes):
            class_counts[c] += (labels == c).sum().item()
    
    # Compute inverse frequency weights
    total = class_counts.sum()
    class_weights = total / (num_classes * class_counts + 1e-8)
    
    # Normalize so minimum weight is 1.0
    class_weights = class_weights / class_weights.min()
    
    print(f"Class weights: {class_weights}")
    
    return class_weights.to(device)


# Example usage
if __name__ == "__main__":
    """
    Test the utility functions.
    """
    print("Testing utility functions...")
    
    # Test loss function creation
    loss_fn = create_loss_function("dice_ce")
    print(f"✓ Created loss function: {loss_fn.__class__.__name__}")
    
    # Test metrics calculator
    metrics_calc = MetricsCalculator()
    print("✓ Created metrics calculator")
    
    # Test with dummy data
    pred = torch.randn(2, 5, 32, 32, 32)  # Batch of 2, 5 classes
    target = torch.randint(0, 5, (2, 1, 32, 32, 32))  # Integer labels
    
    loss = loss_fn(pred, target)
    print(f"✓ Computed loss: {loss.item():.4f}")
    
    metrics = metrics_calc(pred, target, compute_hausdorff=False)
    print(f"✓ Computed metrics: {metrics}")
    
    print("\n✓ All utility tests passed!")
