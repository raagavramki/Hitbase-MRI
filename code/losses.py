"""
Loss Functions for BraTS 2024 Brain Tumor Segmentation

This module contains loss functions for medical image segmentation:
- CombinedLoss: Dice + Cross-Entropy loss
- create_loss_function(): Factory for creating loss functions
- compute_class_weights(): Compute class weights for imbalanced data

Extracted from utils.py as part of the refactoring to improve modularity.
"""

import torch
import torch.nn as nn
from monai.losses import DiceLoss, DiceCELoss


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
    Test the loss functions.
    """
    print("Testing loss functions...")

    # Test loss function creation
    loss_fn = create_loss_function("dice_ce")
    print(f"✓ Created loss function: {loss_fn.__class__.__name__}")

    # Test with dummy data
    pred = torch.randn(2, 5, 32, 32, 32)  # Batch of 2, 5 classes
    target = torch.randint(0, 5, (2, 1, 32, 32, 32))  # Integer labels

    loss = loss_fn(pred, target)
    print(f"✓ Computed loss: {loss.item():.4f}")

    print("\n✓ All loss function tests passed!")
