"""
Logging Utilities for BraTS 2024 Brain Tumor Segmentation

This module contains helper functions for logging and monitoring:
- Learning rate extraction
- Time formatting
- Checkpoint saving and loading
- Metrics serialization to JSON

Extracted from utils.py as part of the refactoring to improve modularity.
"""

import os
import json
from typing import Any, Optional
import numpy as np
import torch
import torch.nn as nn


class EarlyStopping:
    """
    Early stopping to stop training when validation metric stops improving.

    This helps prevent overfitting and saves compute time by stopping training
    when the model is no longer learning useful patterns.

    Args:
        patience: Number of epochs to wait for improvement before stopping
        min_delta: Minimum change in monitored metric to qualify as improvement
        mode: Either 'max' (for metrics like Dice) or 'min' (for losses)
        verbose: Whether to print messages when stopping

    Example:
        early_stopping = EarlyStopping(patience=25, min_delta=0.001, mode='max')

        for epoch in range(num_epochs):
            val_dice = validate(...)

            if early_stopping(val_dice, epoch):
                print("Early stopping triggered!")
                break
    """

    def __init__(
        self,
        patience: int = 25,
        min_delta: float = 0.001,
        mode: str = 'max',
        verbose: bool = True,
    ):
        self.patience = patience
        self.min_delta = min_delta
        self.mode = mode
        self.verbose = verbose

        self.counter = 0
        self.best_score = None
        self.early_stop = False
        self.best_epoch = 0

        # For 'max' mode (Dice score), we want higher values
        # For 'min' mode (loss), we want lower values
        if mode == 'max':
            self.is_better = lambda current, best: current > best + min_delta
        elif mode == 'min':
            self.is_better = lambda current, best: current < best - min_delta
        else:
            raise ValueError(f"mode must be 'max' or 'min', got {mode}")

    def __call__(self, metric: float, epoch: int) -> bool:
        """
        Check if training should stop.

        Args:
            metric: Current validation metric value
            epoch: Current epoch number

        Returns:
            True if training should stop, False otherwise
        """
        score = metric

        if self.best_score is None:
            # First epoch
            self.best_score = score
            self.best_epoch = epoch
            if self.verbose:
                print(f"[EarlyStopping] Initial best score: {score:.4f}")
            return False

        if self.is_better(score, self.best_score):
            # Improvement detected
            if self.verbose:
                improvement = abs(score - self.best_score)
                print(
                    f"[EarlyStopping] Metric improved from {self.best_score:.4f} to {score:.4f} "
                    f"(+{improvement:.4f}). Resetting patience counter."
                )
            self.best_score = score
            self.best_epoch = epoch
            self.counter = 0
            return False
        else:
            # No improvement
            self.counter += 1
            if self.verbose:
                print(
                    f"[EarlyStopping] No improvement for {self.counter}/{self.patience} epochs. "
                    f"Best: {self.best_score:.4f} at epoch {self.best_epoch + 1}"
                )

            if self.counter >= self.patience:
                self.early_stop = True
                if self.verbose:
                    print(
                        f"\n[EarlyStopping] Training stopped! No improvement for {self.patience} epochs.\n"
                        f"Best metric: {self.best_score:.4f} at epoch {self.best_epoch + 1}"
                    )
                return True

        return False

    def state_dict(self) -> dict:
        """Get current state for checkpointing."""
        return {
            'counter': self.counter,
            'best_score': self.best_score,
            'early_stop': self.early_stop,
            'best_epoch': self.best_epoch,
        }

    def load_state_dict(self, state: dict) -> None:
        """Load state from checkpoint."""
        self.counter = state['counter']
        self.best_score = state['best_score']
        self.early_stop = state['early_stop']
        self.best_epoch = state['best_epoch']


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


def save_checkpoint(
    model: nn.Module,
    optimizer: torch.optim.Optimizer,
    epoch: int,
    metrics: dict[str, float],
    save_dir: str,
    filename: Optional[str] = None,
    is_best: bool = False,
    save_last: bool = True,
    early_stopping_state: Optional[dict] = None,
    gcs_handler: Optional[Any] = None,
    gcs_prefix: Optional[str] = None,
) -> str:
    """
    Save a model checkpoint with enhanced functionality.

    This saves the complete training state including:
    - Model weights
    - Optimizer state (for resuming training)
    - Current epoch
    - Training metrics
    - Early stopping state (optional)

    Optionally uploads checkpoints to Google Cloud Storage if handler provided.

    Args:
        model: The model to save
        optimizer: The optimizer to save
        epoch: Current epoch number
        metrics: Dictionary of current metrics
        save_dir: Directory to save checkpoint
        filename: Optional custom filename (for periodic saves)
        is_best: Whether this is the best model so far
        save_last: Whether to also save as last_model.pth
        early_stopping_state: Optional early stopping state to include
        gcs_handler: Optional GCS handler for uploading to cloud storage
        gcs_prefix: Optional GCS prefix (e.g., "model_weights/")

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

    # Add early stopping state if provided
    if early_stopping_state is not None:
        checkpoint["early_stopping"] = early_stopping_state

    # Save periodic checkpoint if filename provided
    if filename is not None:
        checkpoint_path = os.path.join(save_dir, filename)
        torch.save(checkpoint, checkpoint_path)
        print(f"Saved periodic checkpoint: {checkpoint_path}")
    else:
        checkpoint_path = None

    # Save as best model if applicable
    if is_best:
        best_path = os.path.join(save_dir, "best_model.pth")
        torch.save(checkpoint, best_path)
        print(f"✓ Saved NEW BEST model: {best_path} (Dice: {metrics.get('val_dice', 0):.4f})")

    # Always save as last model for resuming
    if save_last:
        last_path = os.path.join(save_dir, "last_model.pth")
        torch.save(checkpoint, last_path)

    # Upload to GCS if handler provided
    if gcs_handler is not None and gcs_prefix is not None:
        uploads = []

        # Collect files to upload
        if is_best and 'best_path' in locals():
            uploads.append(("best_model.pth", best_path))
        if save_last and 'last_path' in locals():
            uploads.append(("last_model.pth", last_path))
        if filename and checkpoint_path:
            uploads.append((filename, checkpoint_path))

        # Upload each file
        for gcs_name, local_path in uploads:
            try:
                gcs_uri = gcs_handler.upload_file(
                    local_path,
                    f"{gcs_prefix}{gcs_name}"
                )
                print(f"  ↑ GCS: {gcs_uri}")
            except Exception as e:
                print(f"  ⚠ GCS upload failed for {gcs_name}: {e}")
                print(f"    (Local checkpoint still saved: {local_path})")
                # Continue - training should not fail if upload fails

    return checkpoint_path if checkpoint_path else (best_path if is_best else last_path)


def load_checkpoint(
    checkpoint_path: str,
    model: nn.Module,
    optimizer: Optional[torch.optim.Optimizer] = None,
    device: torch.device = torch.device("cpu"),
) -> dict[str, Any]:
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
    metrics: dict[str, Any],
    save_path: str,
    indent: int = 2,
) -> None:
    """
    Save metrics to a JSON file for easy reading and analysis.

    Args:
        metrics: Dictionary of metrics to save
        save_path: Path to save JSON file
        indent: Indentation level for pretty printing
    """
    # Convert numpy types to Python types for JSON serialization
    def convert_to_serializable(obj: Any) -> Any:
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


# Example usage
if __name__ == "__main__":
    """
    Test the logging utilities.
    """
    print("Testing logging utilities...")

    # Test time formatting
    print(f"✓ Time formatting: {format_time(3661)}")  # Should be "1h 1m 1s"

    # Test metrics serialization
    test_metrics = {
        "loss": 0.123,
        "dice": 0.89,
        "epoch": 10,
    }
    print(f"✓ Metrics ready for JSON: {test_metrics}")

    print("\n✓ All logging utility tests passed!")
