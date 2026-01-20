"""
Training Module for BraTS 2024 Brain Tumor Segmentation

This module handles the complete training pipeline:
- Training loop with gradient accumulation support
- Validation with sliding window inference
- Learning rate scheduling
- Checkpointing at regular intervals
- WandB logging for experiment tracking
- Early stopping support
- Mixed precision training for H100 optimization

The training is designed to maximize H100 GPU utilization while maintaining
flexibility for smaller GPUs through configurable batch sizes and gradient accumulation.
"""

import os
import time
from typing import Optional, Any
import numpy as np
import torch
import torch.nn as nn
from torch.cuda.amp import autocast, GradScaler
from tqdm import tqdm

from monai.inferers import sliding_window_inference
from monai.data import decollate_batch

# Import our custom modules
from metrics import MetricsCalculator
from logging_utils import (
    EarlyStopping,
    save_checkpoint,
    load_checkpoint,
    get_lr,
    format_time,
)


class Trainer:
    """
    Comprehensive trainer for brain tumor segmentation.
    
    This class encapsulates the complete training loop including:
    - Forward and backward passes
    - Gradient accumulation for effective large batch training
    - Mixed precision training for faster computation
    - Validation with sliding window inference
    - Checkpointing and model saving
    - Integration with Weights & Biases for experiment tracking
    """
    
    def __init__(
        self,
        model: nn.Module,
        optimizer: torch.optim.Optimizer,
        loss_fn: nn.Module,
        device: torch.device,
        scheduler: Optional[torch.optim.lr_scheduler._LRScheduler] = None,
        scaler: Optional[GradScaler] = None,
        accumulation_steps: int = 1,
        max_grad_norm: Optional[float] = None,
        use_wandb: bool = False,
        wandb_run=None,
        amp_dtype: torch.dtype = torch.float16,
        hd95_epoch_interval: int = 15,
        hd95_max_batches: Optional[int] = 8,
        gcs_handler: Optional[Any] = None,
        gcs_checkpoint_prefix: Optional[str] = None,
        vertex_callback: Optional[Any] = None,
    ):
        """
        Initialize the trainer.

        Args:
            model: The neural network model to train
            optimizer: Optimizer for updating model weights
            loss_fn: Loss function to minimize
            device: Device to train on (cuda/cpu)
            scheduler: Optional learning rate scheduler
            scaler: Optional GradScaler for mixed precision training
            accumulation_steps: Number of steps to accumulate gradients
                               Effective batch size = batch_size * accumulation_steps
            max_grad_norm: Maximum gradient norm for clipping (None = no clipping)
            use_wandb: Whether to log to Weights & Biases
            wandb_run: WandB run object for logging
            amp_dtype: Data type for automatic mixed precision
            hd95_epoch_interval: Interval for computing Hausdorff distance
            hd95_max_batches: Max batches for HD95 computation
            gcs_handler: Optional GCS handler for uploading checkpoints to cloud
            gcs_checkpoint_prefix: GCS prefix for checkpoints (e.g., "model_weights/")
            vertex_callback: Optional Vertex AI callback for metrics reporting
        """
        self.model = model
        self.optimizer = optimizer
        self.loss_fn = loss_fn
        self.device = device
        self.scheduler = scheduler
        self.scaler = scaler if scaler is not None else torch.amp.GradScaler("cuda")
        self.accumulation_steps = accumulation_steps
        self.max_grad_norm = max_grad_norm
        self.use_wandb = use_wandb
        self.wandb_run = wandb_run

        # Metrics calculator
        self.metrics_calc = MetricsCalculator(include_background=False)

        # Training history
        self.train_losses = []
        self.val_losses = []
        self.val_dice = []
        self.val_hausdorff = []
        self.best_val_metric = 0.0
        self.best_epoch = 0

        self.amp_dtype = amp_dtype
        self.hd95_epoch_interval = hd95_epoch_interval
        self.hd95_max_batches = hd95_max_batches

        # GCS and Vertex AI support
        self.gcs_handler = gcs_handler
        self.gcs_checkpoint_prefix = gcs_checkpoint_prefix
        self.vertex_callback = vertex_callback

    
    def train_epoch(
        self,
        train_loader: torch.utils.data.DataLoader,
        epoch: int,
    ) -> dict[str, float]:
        """
        Train for one epoch.
        
        This implements the standard training loop with several optimizations:
        - Mixed precision training for faster computation
        - Gradient accumulation for effective large batch training
        - Gradient clipping to prevent instability
        - Progress bar for monitoring
        
        Args:
            train_loader: DataLoader for training data
            epoch: Current epoch number
            
        Returns:
            Dictionary with training metrics
        """
        self.model.train()
        
        epoch_loss = 0.0
        num_batches = len(train_loader)
        
        # Create progress bar
        pbar = tqdm(
            enumerate(train_loader),
            total=num_batches,
            desc=f"Epoch {epoch}",
            leave=True,
        )
        
        # Zero gradients at the start
        self.optimizer.zero_grad()
        
        for batch_idx, batch_data in pbar:
            # Move data to device
            images = batch_data["image"].to(self.device)
            labels = batch_data["seg"].to(self.device)
            
            # Forward pass with mixed precision
            with torch.amp.autocast('cuda', dtype=self.amp_dtype):
                outputs = self.model(images)
                loss = self.loss_fn(outputs, labels)
                
                # Scale loss for gradient accumulation
                loss = loss / self.accumulation_steps
            
            # Backward pass with gradient scaling
            self.scaler.scale(loss).backward()
            
            # Update weights every accumulation_steps
            if (batch_idx + 1) % self.accumulation_steps == 0:
                # Gradient clipping if specified
                if self.max_grad_norm is not None:
                    self.scaler.unscale_(self.optimizer)
                    nn.utils.clip_grad_norm_(
                        self.model.parameters(),
                        self.max_grad_norm
                    )
                
                # Optimizer step with gradient scaling
                self.scaler.step(self.optimizer)
                self.scaler.update()
                self.optimizer.zero_grad()
            
            # Track loss (unscaled)
            epoch_loss += loss.item() * self.accumulation_steps
            
            # Update progress bar
            current_loss = epoch_loss / (batch_idx + 1)
            pbar.set_postfix({
                "loss": f"{current_loss:.4f}",
                "lr": f"{get_lr(self.optimizer):.6f}"
            })
        
        # Compute average loss
        avg_loss = epoch_loss / num_batches
        
        # Update learning rate if scheduler is provided
        if self.scheduler is not None:
            self.scheduler.step()
        
        # Store in history
        self.train_losses.append(avg_loss)
        
        metrics = {
            "train_loss": avg_loss,
            "learning_rate": get_lr(self.optimizer),
        }
        
        # Log to WandB if enabled
        if self.use_wandb and self.wandb_run is not None:
            self.wandb_run.log({f"train/{k}": v for k, v in metrics.items()}, step=epoch)
        
        return metrics
    
    @torch.no_grad()
    def validate(
        self,
        val_loader: torch.utils.data.DataLoader,
        epoch: int,
        roi_size: tuple[int, int, int] = (128, 128, 128),
        overlap: float = 0.5,
        early_stopping: Optional[EarlyStopping] = None,
        compute_hd95: bool = True,
        max_hd95_batches: Optional[int] = None,
    ) -> dict[str, float]:
        """
        Validate the model on validation data.
        
        This uses sliding window inference for robust predictions on full-resolution images.
        The sliding window approach:
        1. Divides the image into overlapping patches
        2. Runs inference on each patch
        3. Averages predictions in overlapping regions
        4. Combines into final prediction
        
        This is more accurate than center-cropping or resizing but slower.
        
        Args:
            val_loader: DataLoader for validation data
            epoch: Current epoch number
            roi_size: Size of sliding window
            overlap: Overlap ratio between adjacent windows
            
        Returns:
            Dictionary with validation metrics
        """
        self.model.eval()
        
        val_loss = 0.0
        self.metrics_calc.reset()
        hd95_values = []
        
        pbar = tqdm(
            val_loader,
            desc=f"Validation",
            leave=False,
        )
        
        for batch_idx, batch_data in enumerate(pbar):
            images = batch_data["image"].to(self.device)
            labels = batch_data["seg"].to(self.device)
            
            # Sliding window inference
            outputs = sliding_window_inference(
                inputs=images,
                roi_size=roi_size,
                sw_batch_size=2,  # Process two windows at a time (2x faster on H100)
                predictor=self.model,
                overlap=overlap,
            )
            
            # Compute loss
            loss = self.loss_fn(outputs, labels)
            val_loss += loss.item()

            compute_hd95_batch = compute_hd95 and (
                max_hd95_batches is None or batch_idx < max_hd95_batches
            )
            
            # Compute metrics (Dice score)
            metrics = self.metrics_calc(outputs, labels, compute_hausdorff=compute_hd95_batch)
            dice_batch = metrics["dice"]
            hd95_batch = metrics.get("hausdorff95", None)
            if hd95_batch is not None:
                hd95_values.append(hd95_batch)
            
            # Update progress bar
            if compute_hd95_batch and hd95_batch is not None:
                pbar.set_postfix({
                    "dice": f"{dice_batch:.4f}",
                    "hd95": f"{hd95_batch:.2f}",
                })
            else:
                pbar.set_postfix({"dice": f"{dice_batch:.4f}"})
        
        # Aggregate metrics
        # avg_val_loss = val_loss / len(val_loader)
        # dice_score = self.metrics_calc.dice_metric.aggregate().item()
        # self.metrics_calc.reset()

        # Aggregate metrics
        avg_val_loss = val_loss / len(val_loader)

        # Handle MONAI's (metric_tensor, not_nans_tensor) return
        dice_result = self.metrics_calc.dice_metric.aggregate()
        dice_tensor = dice_result[0] if isinstance(dice_result, tuple) else dice_result
        dice_score = dice_tensor.mean().item()

        if compute_hd95:
            if hd95_values:
                # mean over batches (each batch is already averaged over subjects/classes)
                val_hausdorff = float(np.mean(hd95_values))

            else:
                # Fallback: aggregate directly from the MONAI metric
                hausdorff_result = self.metrics_calc.hausdorff_metric.aggregate()
                hausdorff_tensor = (
                    hausdorff_result[0]
                    if isinstance(hausdorff_result, tuple)
                    else hausdorff_result
                )
                val_hausdorff = hausdorff_tensor.mean().item()

        self.metrics_calc.reset()
        
        # Store in history
        self.val_losses.append(avg_val_loss)
        self.val_dice.append(dice_score)
        if compute_hd95:
            self.val_hausdorff.append(val_hausdorff)
        
        if compute_hd95:
            metrics = {
                "val_loss": avg_val_loss,
                "val_dice": dice_score,
                "val_hausdorff": val_hausdorff,
            }
        else:
            metrics = {
                "val_loss": avg_val_loss,
                "val_dice": dice_score,
            }
        
        # Check if this is the best model
        if early_stopping is not None:
            # Use EarlyStopping's notion of "better" (respects min_delta)
            is_best = early_stopping.is_better(dice_score, self.best_val_metric)
        else:
            is_best = dice_score > self.best_val_metric

        if is_best:
            self.best_val_metric = dice_score
            self.best_epoch = epoch
        
        # Log to WandB if enabled
        if self.use_wandb and self.wandb_run is not None:
            self.wandb_run.log({f"val/{k}": v for k, v in metrics.items()}, step=epoch)
            self.wandb_run.log({"best_val_dice": self.best_val_metric}, step=epoch)
        
        return metrics
    
    def train(
        self,
        train_loader: torch.utils.data.DataLoader,
        val_loader: torch.utils.data.DataLoader,
        num_epochs: int,
        checkpoint_dir: str,
        val_interval: int = 1,
        checkpoint_interval: int = 5,
        start_epoch: int = 0,
        early_stopping: Optional[EarlyStopping] = None,
    ) -> dict[str, list[float]]:
        """
        Complete training loop for multiple epochs with early stopping.

        This orchestrates the entire training process:
        - Trains for specified number of epochs (or until early stopping)
        - Validates at regular intervals
        - Saves checkpoints periodically (best, last, and periodic)
        - Tracks best model
        - Early stopping to prevent overfitting and save compute
        - Provides timing estimates

        Args:
            train_loader: DataLoader for training data
            val_loader: DataLoader for validation data
            num_epochs: Maximum number of epochs to train
            checkpoint_dir: Directory to save checkpoints
            val_interval: How often to run validation (in epochs)
            checkpoint_interval: How often to save periodic checkpoints (in epochs)
            start_epoch: Starting epoch (for resuming training)
            early_stopping: Optional EarlyStopping instance for automatic stopping

        Returns:
            Dictionary with training history
        """
        print(f"\n{'='*60}")
        print(f"Starting training from epoch {start_epoch} to {num_epochs}")
        print(f"Device: {self.device}")
        print(f"Effective batch size: {train_loader.batch_size * self.accumulation_steps}")
        print(f"{'='*60}\n")
        
        # Create checkpoint directory
        os.makedirs(checkpoint_dir, exist_ok=True)
        
        # Training loop
        start_time = time.time()
        
        for epoch in range(start_epoch, num_epochs):
            epoch_start = time.time()
            
            # Train for one epoch
            train_metrics = self.train_epoch(train_loader, epoch)
            
            # # Validation
            # if (epoch + 1) % val_interval == 0:
            #     val_metrics = self.validate(val_loader, epoch, early_stopping=early_stopping)
            
            if (epoch + 1) % val_interval == 0:
                # Decide if we compute HD95 this validation epoch
                if self.hd95_epoch_interval is None or self.hd95_epoch_interval <= 0:
                    compute_hd95 = True  # old behavior
                else:
                    compute_hd95 = (
                        ((epoch + 1) % self.hd95_epoch_interval == 0)
                        or ((epoch + 1) == num_epochs)
                    )

                val_metrics = self.validate(
                    val_loader,
                    epoch,
                    early_stopping=early_stopping,
                    compute_hd95=compute_hd95,
                    max_hd95_batches=self.hd95_max_batches,
                )

                # Print epoch summary
                print(f"\nEpoch {epoch + 1}/{num_epochs}")
                print(f"  Train Loss: {train_metrics['train_loss']:.4f}")
                print(f"  Val Loss: {val_metrics['val_loss']:.4f}")
                print(f"  Val Dice: {val_metrics['val_dice']:.4f}")
                if 'val_hausdorff' in val_metrics:
                    print(f"  Val HD95: {val_metrics['val_hausdorff']:.2f}")
                print(f"  Best Dice: {self.best_val_metric:.4f} (Epoch {self.best_epoch + 1})")
                print(f"  LR: {train_metrics['learning_rate']:.6f}")

                # Report metrics to Vertex AI (if enabled)
                if self.vertex_callback is not None:
                    self.vertex_callback.on_epoch_end(epoch, val_metrics)

                # Check if this is the best model
                is_best = (epoch == self.best_epoch)

                # Prepare early stopping state for checkpointing
                early_stopping_state = early_stopping.state_dict() if early_stopping else None

                # Save periodic checkpoint
                periodic_filename = None
                if (epoch + 1) % checkpoint_interval == 0:
                    periodic_filename = f"epoch_{epoch + 1:03d}.pth"

                # Save checkpoint (always saves last, saves best if is_best, saves periodic if filename)
                save_checkpoint(
                    model=self.model,
                    optimizer=self.optimizer,
                    epoch=epoch + 1,
                    metrics={**train_metrics, **val_metrics},
                    save_dir=checkpoint_dir,
                    filename=periodic_filename,
                    is_best=is_best,
                    save_last=True,
                    early_stopping_state=early_stopping_state,
                    gcs_handler=self.gcs_handler,
                    gcs_prefix=self.gcs_checkpoint_prefix,
                )

                # Check early stopping
                if early_stopping is not None:
                    if early_stopping(val_metrics['val_dice'], epoch):
                        print(f"\n{'='*60}")
                        print(f"Early stopping triggered at epoch {epoch + 1}")
                        print(f"Best validation Dice: {self.best_val_metric:.4f} at epoch {self.best_epoch + 1}")
                        print(f"{'='*60}\n")
                        break
            
            # Time estimation
            epoch_time = time.time() - epoch_start
            total_time = time.time() - start_time
            avg_epoch_time = total_time / (epoch - start_epoch + 1)
            remaining_epochs = num_epochs - epoch - 1
            eta = remaining_epochs * avg_epoch_time
            
            print(f"  Epoch time: {format_time(epoch_time)}")
            print(f"  ETA: {format_time(eta)}\n")
        
        # Save final checkpoint
        save_checkpoint(
            model=self.model,
            optimizer=self.optimizer,
            epoch=num_epochs,
            metrics={
                "train_loss": self.train_losses[-1],
                "val_dice": self.val_dice[-1] if self.val_dice else 0.0,
                "val_hausdorff": self.val_hausdorff[-1] if self.val_hausdorff else 0.0,
            },
            save_dir=checkpoint_dir,
            filename="final_model.pth",
            gcs_handler=self.gcs_handler,
            gcs_prefix=self.gcs_checkpoint_prefix,
        )

        # Print training summary
        total_time = time.time() - start_time
        print(f"\n{'='*60}")
        print(f"Training completed!")
        print(f"Total time: {format_time(total_time)}")
        print(f"Best validation Dice: {self.best_val_metric:.4f} at epoch {self.best_epoch + 1}")
        print(f"{'='*60}\n")

        return {
            "train_losses": self.train_losses,
            "val_losses": self.val_losses,
            "val_dice": self.val_dice,
            "val_hausdorff": self.val_hausdorff,
        }

def create_trainer(
    model: nn.Module,
    optimizer: torch.optim.Optimizer,
    loss_fn: nn.Module,
    device: torch.device,
    scheduler: Optional[torch.optim.lr_scheduler._LRScheduler] = None,
    use_amp: bool = True,
    amp_dtype: torch.dtype = torch.float16,
    accumulation_steps: int = 1,
    max_grad_norm: float = 1.0,
    use_wandb: bool = False,
    wandb_run=None,
    hd95_epoch_interval: int = 15,
    hd95_max_batches: Optional[int] = 8,
    gcs_handler: Optional[Any] = None,
    gcs_checkpoint_prefix: Optional[str] = None,
    vertex_callback: Optional[Any] = None,
) -> Trainer:
    """
    Factory function to create a trainer with common settings.

    Args:
        model: Neural network model
        optimizer: Optimizer
        loss_fn: Loss function
        device: Training device
        scheduler: Optional LR scheduler
        use_amp: Whether to use mixed precision training
        amp_dtype: Data type for automatic mixed precision (torch.float16 or torch.bfloat16)
        accumulation_steps: Gradient accumulation steps
        max_grad_norm: Maximum gradient norm for clipping
        use_wandb: Whether to use WandB logging
        wandb_run: WandB run object
        hd95_epoch_interval: Interval for computing HD95 metric
        hd95_max_batches: Max batches for HD95 computation
        gcs_handler: Optional GCS handler for checkpoint uploads
        gcs_checkpoint_prefix: GCS prefix for checkpoints
        vertex_callback: Optional Vertex AI callback

    Returns:
        Configured Trainer instance
    """
    scaler = torch.amp.GradScaler("cuda") if use_amp else None

    trainer = Trainer(
        model=model,
        optimizer=optimizer,
        loss_fn=loss_fn,
        device=device,
        scheduler=scheduler,
        scaler=scaler,
        accumulation_steps=accumulation_steps,
        max_grad_norm=max_grad_norm,
        use_wandb=use_wandb,
        wandb_run=wandb_run,
        amp_dtype=amp_dtype,
        hd95_epoch_interval=hd95_epoch_interval,
        hd95_max_batches=hd95_max_batches,
        gcs_handler=gcs_handler,
        gcs_checkpoint_prefix=gcs_checkpoint_prefix,
        vertex_callback=vertex_callback,
    )

    return trainer