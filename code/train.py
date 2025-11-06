"""
Main Training Script for BraTS 2024 Brain Tumor Segmentation

This is the central script that brings together all components:
- Initializes models, optimizers, and data loaders
- Configures Weights & Biases for experiment tracking
- Manages training configuration (hyperparameters, paths, etc.)
- Executes the training loop
- Supports both baseline and augmented training modes

Usage:
    python train.py --config base    # Train with baseline transforms
    python train.py --config aug     # Train with augmented transforms
    python train.py --resume_from checkpoint.pth  # Resume training
"""

import argparse
import os
import sys
from pathlib import Path
from typing import Dict, Optional
import torch
import torch.optim as optim

# Optional: Weights & Biases for experiment tracking
try:
    import wandb
    WANDB_AVAILABLE = True
except ImportError:
    WANDB_AVAILABLE = False
    print("Warning: wandb not installed. Install with: pip install wandb")

# Import our custom modules
from data_handling import prepare_brats_data, create_data_loaders
from models import create_model, print_model_summary
from utils import create_loss_function
from training import create_trainer


class TrainingConfig:
    """
    Configuration class for training hyperparameters and settings.
    
    This centralizes all training configuration in one place, making it easy to:
    - Experiment with different hyperparameters
    - Switch between different hardware setups
    - Resume training with the same settings
    - Track experiments systematically
    """
    
    def __init__(self):
        # ==================== Data Configuration ====================
        # Paths to your BraTS data directories
        self.data_roots = [
            "../data/training_data1_v2",
            "../data/training_data_additional",
        ]
        self.metadata_path = None  # Optional: path to metadata CSV
        self.val_split = 0.2  # 20% for validation
        self.random_seed = 42
        
        # ==================== Model Configuration ====================
        self.model_name = "swin_unetr"
        self.in_channels = 4  # T1, T1ce, T2, FLAIR
        self.out_channels = 5  # Background + 4 tumor regions
        self.feature_size = 48  # Model capacity (24, 48, or 96)
        self.use_checkpoint = False  # Gradient checkpointing for memory saving
        
        # ==================== Training Configuration ====================
        self.num_epochs = 300  # Total epochs to train
        self.batch_size = 1  # Per-GPU batch size
        self.accumulation_steps = 4  # Effective batch size = batch_size * accumulation_steps
        self.learning_rate = 1e-4
        self.weight_decay = 1e-5
        self.max_grad_norm = 1.0  # Gradient clipping threshold
        
        # ==================== Data Loading Configuration ====================
        self.num_workers = 4  # Number of parallel data loading workers
        self.cache_rate = 0.0  # Fraction of data to cache in RAM (0.0 = no caching)
        self.spacing = (1.0, 1.0, 1.0)  # Target voxel spacing in mm
        self.roi_size = (96, 96, 96)  # Patch size for training
        
        # ==================== Augmentation Configuration ====================
        self.use_augmentation = False  # Whether to use advanced augmentations
        
        # ==================== Loss Configuration ====================
        self.loss_type = "dice_ce"  # Combined Dice and Cross-Entropy loss
        self.include_background = False  # Exclude background from loss calculation
        
        # ==================== Optimization Configuration ====================
        self.optimizer_type = "adamw"  # Adam with weight decay
        self.scheduler_type = "cosine"  # Cosine annealing learning rate schedule
        self.warmup_epochs = 10  # Number of warmup epochs
        
        # ==================== Validation Configuration ====================
        self.val_interval = 1  # Validate every N epochs
        self.val_roi_size = (96, 96, 96)  # Sliding window size for validation
        self.val_overlap = 0.5  # Overlap ratio for sliding window
        
        # ==================== Checkpointing Configuration ====================
        self.checkpoint_dir = "./checkpoints"
        self.checkpoint_interval = 10  # Save checkpoint every N epochs
        
        # ==================== Mixed Precision Configuration ====================
        self.use_amp = True  # Automatic Mixed Precision for faster training
        
        # ==================== WandB Configuration ====================
        self.use_wandb = False  # Enable Weights & Biases logging
        self.wandb_project = "brats-2024-segmentation"
        self.wandb_entity = None  # Your WandB username/team
        self.experiment_name = None  # Will be auto-generated if None
    
    def to_dict(self) -> Dict:
        """Convert configuration to dictionary for logging."""
        return {k: v for k, v in self.__dict__.items() if not k.startswith('_')}
    
    def __repr__(self) -> str:
        """Pretty print configuration."""
        config_str = "\n" + "="*60 + "\n"
        config_str += "Training Configuration\n"
        config_str += "="*60 + "\n"
        for key, value in self.to_dict().items():
            config_str += f"{key:30s}: {value}\n"
        config_str += "="*60 + "\n"
        return config_str


def setup_wandb(config: TrainingConfig, model_type: str = "base"):
    """
    Initialize Weights & Biases for experiment tracking.
    
    WandB provides:
    - Automatic logging of metrics and losses
    - Hyperparameter tracking
    - Model versioning
    - Comparison across experiments
    - Team collaboration features
    
    Args:
        config: Training configuration
        model_type: Type of model ('base' or 'augmented')
        
    Returns:
        WandB run object or None if WandB is not available
    """
    if not WANDB_AVAILABLE or not config.use_wandb:
        print("WandB logging disabled")
        return None
    
    # Generate experiment name if not provided
    if config.experiment_name is None:
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        config.experiment_name = f"swin_unetr_{model_type}_{timestamp}"
    
    # Initialize WandB
    run = wandb.init(
        project=config.wandb_project,
        entity=config.wandb_entity,
        name=config.experiment_name,
        config=config.to_dict(),
        tags=[model_type, config.model_name],
    )
    
    print(f"✓ WandB initialized: {run.url}")
    
    return run


def create_optimizer(model: torch.nn.Module, config: TrainingConfig) -> optim.Optimizer:
    """
    Create an optimizer based on configuration.
    
    AdamW is the standard choice for transformer-based models because:
    - It decouples weight decay from gradient updates (unlike Adam)
    - This leads to better generalization
    - It's less sensitive to learning rate tuning
    
    Args:
        model: The model to optimize
        config: Training configuration
        
    Returns:
        Configured optimizer
    """
    if config.optimizer_type.lower() == "adamw":
        optimizer = optim.AdamW(
            model.parameters(),
            lr=config.learning_rate,
            weight_decay=config.weight_decay,
        )
    elif config.optimizer_type.lower() == "adam":
        optimizer = optim.Adam(
            model.parameters(),
            lr=config.learning_rate,
        )
    elif config.optimizer_type.lower() == "sgd":
        optimizer = optim.SGD(
            model.parameters(),
            lr=config.learning_rate,
            momentum=0.9,
            weight_decay=config.weight_decay,
        )
    else:
        raise ValueError(f"Unknown optimizer: {config.optimizer_type}")
    
    return optimizer


def create_scheduler(
    optimizer: optim.Optimizer,
    config: TrainingConfig,
    num_training_steps: int,
) -> Optional[optim.lr_scheduler._LRScheduler]:
    """
    Create a learning rate scheduler.
    
    Learning rate scheduling is crucial for training deep networks:
    - Warmup: Gradually increases LR to prevent early instability
    - Cosine annealing: Smoothly decreases LR for better convergence
    
    Args:
        optimizer: The optimizer to schedule
        config: Training configuration
        num_training_steps: Total number of training steps
        
    Returns:
        Configured scheduler or None
    """
    if config.scheduler_type is None:
        return None
    
    if config.scheduler_type.lower() == "cosine":
        # Cosine annealing with warmup
        def lr_lambda(current_step):
            if current_step < config.warmup_epochs:
                # Linear warmup
                return float(current_step) / float(max(1, config.warmup_epochs))
            # Cosine annealing after warmup
            progress = float(current_step - config.warmup_epochs) / float(
                max(1, num_training_steps - config.warmup_epochs)
            )
            return max(0.0, 0.5 * (1.0 + torch.cos(torch.tensor(progress * 3.14159265359))))
        
        scheduler = optim.lr_scheduler.LambdaLR(optimizer, lr_lambda)
    elif config.scheduler_type.lower() == "step":
        # Step decay every 30 epochs
        scheduler = optim.lr_scheduler.StepLR(optimizer, step_size=30, gamma=0.1)
    else:
        raise ValueError(f"Unknown scheduler: {config.scheduler_type}")
    
    return scheduler

# def main(args):
#     """
#     Main training function that orchestrates the entire pipeline.
    
#     This function:
#     1. Loads and prepares the data
#     2. Creates the model, optimizer, and loss function
#     3. Sets up WandB logging
#     4. Initializes the trainer
#     5. Executes the training loop
#     6. Saves the final model
#     """
#     # ==================== Configuration ====================
#     config = TrainingConfig()
    
#     # Update config based on command line arguments
#     if args.config == "aug":
#         config.use_augmentation = True
#         config.experiment_name = "swin_unetr_augmented"
#     else:
#         config.experiment_name = "swin_unetr_base"
    
#     # Override config with command line arguments if provided
#     if args.batch_size is not None:
#         config.batch_size = args.batch_size
#     if args.learning_rate is not None:
#         config.learning_rate = args.learning_rate
#     if args.epochs is not None:
#         config.num_epochs = args.epochs
#     if args.checkpoint_dir is not None:
#         config.checkpoint_dir = args.checkpoint_dir
    
#     # Enable WandB if requested
#     if args.use_wandb:
#         config.use_wandb = True
    
#     # Print configuration
#     print(config)
    
#     # ==================== Device Setup ====================
#     device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
#     print(f"Using device: {device}")
#     if torch.cuda.is_available():
#         print(f"GPU: {torch.cuda.get_device_name(0)}")
#         print(f"GPU Memory: {torch.cuda.get_device_properties(0).total_memory / 1e9:.2f} GB")
    
#     # ==================== Data Preparation ====================
#     print("\n" + "="*60)
#     print("Preparing Data")
#     print("="*60)
    
#     # Index and split data
#     train_df, val_df = prepare_brats_data(
#         data_roots=config.data_roots,
#         metadata_path=config.metadata_path,
#         val_split=config.val_split,
#         random_state=config.random_seed,
#     )
    
#     # Convert DataFrames to list of dictionaries for MONAI
#     train_subjects = train_df.to_dict('records')
#     val_subjects = val_df.to_dict('records')
    
#     # Create data loaders
#     train_loader, val_loader = create_data_loaders(
#         train_subjects=train_subjects,
#         val_subjects=val_subjects,
#         batch_size=config.batch_size,
#         num_workers=config.num_workers,
#         cache_rate=config.cache_rate,
#         augmented=config.use_augmentation,
#         spacing=config.spacing,
#         roi_size=config.roi_size,
#     )
    
#     print(f"Train batches: {len(train_loader)}")
#     print(f"Val batches: {len(val_loader)}")
    
#     # ==================== Model Creation ====================
#     print("\n" + "="*60)
#     print("Creating Model")
#     print("="*60)
    
#     model = create_model(
#         model_name=config.model_name,
#         in_channels=config.in_channels,
#         out_channels=config.out_channels,
#         img_size=config.roi_size,
#         feature_size=config.feature_size,
#         use_checkpoint=config.use_checkpoint,
#     )
#     model = model.to(device)
    
#     print_model_summary(model, model_name="SwinUNETR")
    
#     # ==================== Loss Function ====================
#     loss_fn = create_loss_function(
#         loss_type=config.loss_type,
#         include_background=config.include_background,
#     )
    
#     # ==================== Optimizer & Scheduler ====================
#     optimizer = create_optimizer(model, config)
#     scheduler = create_scheduler(optimizer, config, config.num_epochs)
    
#     # ==================== WandB Setup ====================
#     wandb_run = setup_wandb(config, model_type="augmented" if config.use_augmentation else "base")
    
#     # ==================== Trainer Creation ====================
#     trainer = create_trainer(
#         model=model,
#         optimizer=optimizer,
#         loss_fn=loss_fn,
#         device=device,
#         scheduler=scheduler,
#         use_amp=config.use_amp,
#         accumulation_steps=config.accumulation_steps,
#         max_grad_norm=config.max_grad_norm,
#         use_wandb=config.use_wandb,
#         wandb_run=wandb_run,
#     )
    
#     # ==================== Resume from Checkpoint (if specified) ====================
#     start_epoch = 0
#     if args.resume_from:
#         from utils import load_checkpoint
#         checkpoint_data = load_checkpoint(
#             checkpoint_path=args.resume_from,
#             model=model,
#             optimizer=optimizer,
#             device=device,
#         )
#         start_epoch = checkpoint_data.get("epoch", 0)
#         print(f"Resuming from epoch {start_epoch}")
    
#     # ==================== Training ====================
#     print("\n" + "="*60)
#     print("Starting Training")
#     print("="*60 + "\n")
    
#     history = trainer.train(
#         train_loader=train_loader,
#         val_loader=val_loader,
#         num_epochs=config.num_epochs,
#         checkpoint_dir=config.checkpoint_dir,
#         val_interval=config.val_interval,
#         checkpoint_interval=config.checkpoint_interval,
#         start_epoch=start_epoch,
#     )
    
#     # ==================== Finalization ====================
#     if wandb_run is not None:
#         wandb_run.finish()
    
#     print("\n✓ Training completed successfully!")
#     print(f"Best model saved in: {config.checkpoint_dir}")

def main(args):
    """
    Main training function that orchestrates the entire pipeline.
    
    This function:
    1. Loads and prepares the data
    2. Creates the model, optimizer, and loss function
    3. Sets up WandB logging
    4. Initializes the trainer
    5. Executes the training loop
    6. Saves the final model
    """
    # ==================== Configuration ====================
    config = TrainingConfig()

    # === NEW: read overrides from run_training.py via environment ===
    print("\n[Config] Reading environment variables from run_training.py...")

    if os.getenv("BRATS_BATCH_SIZE"):
        config.batch_size = int(os.getenv("BRATS_BATCH_SIZE"))
    if os.getenv("BRATS_ACCUMULATION_STEPS"):
        config.accumulation_steps = int(os.getenv("BRATS_ACCUMULATION_STEPS"))
    if os.getenv("BRATS_NUM_WORKERS"):
        config.num_workers = int(os.getenv("BRATS_NUM_WORKERS"))
    if os.getenv("BRATS_CACHE_RATE"):
        config.cache_rate = float(os.getenv("BRATS_CACHE_RATE"))
    if os.getenv("BRATS_FEATURE_SIZE"):
        config.feature_size = int(os.getenv("BRATS_FEATURE_SIZE"))
    if os.getenv("BRATS_USE_CHECKPOINT"):
        config.use_checkpoint = os.getenv("BRATS_USE_CHECKPOINT").lower() == "true"

    if os.getenv("BRATS_ROI_SIZE"):
        roi_tuple = tuple(map(int, os.getenv("BRATS_ROI_SIZE").split(",")))
        config.roi_size = roi_tuple
        # keep validation window consistent unless you explicitly change it
        config.val_roi_size = roi_tuple

    print("[Config] Environment variables applied.\n")
    # === END NEW BLOCK ===

    # Update config based on command line arguments
    if args.config == "aug":
        config.use_augmentation = True
        config.experiment_name = "swin_unetr_augmented"
    else:
        config.experiment_name = "swin_unetr_base"
    
    # Override config with command line arguments if provided
    if args.batch_size is not None:
        config.batch_size = args.batch_size
    if args.learning_rate is not None:
        config.learning_rate = args.learning_rate
    if args.epochs is not None:
        config.num_epochs = args.epochs
    if args.checkpoint_dir is not None:
        config.checkpoint_dir = args.checkpoint_dir
    
    # Enable WandB if requested
    if args.use_wandb:
        config.use_wandb = True
    
    # Print configuration
    print(config)
    
    # ==================== Device Setup ====================
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Using device: {device}")
    if device.type == "cuda":
        if torch.cuda.is_bf16_supported():
            amp_dtype = torch.bfloat16
            print("Hardware supports BF16. Using BF16 for mixed precision.")
        else:
            amp_dtype = torch.float16
            print("Hardware does not support BF16. Using FP16 for mixed precision.")
    else:
        amp_dtype = torch.float32 

    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")
        print(f"GPU Memory: {torch.cuda.get_device_properties(0).total_memory / 1e9:.2f} GB")
    
    # ==================== Data Preparation ====================
    print("\n" + "="*60)
    print("Preparing Data")
    print("="*60)
    
    # Index and split data
    train_df, val_df = prepare_brats_data(
        data_roots=config.data_roots,
        metadata_path=config.metadata_path,
        val_split=config.val_split,
        random_state=config.random_seed,
    )
    
    # Convert DataFrames to list of dictionaries for MONAI
    train_subjects = train_df.to_dict('records')
    val_subjects = val_df.to_dict('records')
    
    # Create data loaders
    train_loader, val_loader = create_data_loaders(
        train_subjects=train_subjects,
        val_subjects=val_subjects,
        batch_size=config.batch_size,
        num_workers=config.num_workers,
        cache_rate=config.cache_rate,
        augmented=config.use_augmentation,
        spacing=config.spacing,
        roi_size=config.roi_size,
    )
    
    print(f"Train batches: {len(train_loader)}")
    print(f"Val batches: {len(val_loader)}")
    
    # ==================== Model Creation ====================
    print("\n" + "="*60)
    print("Creating Model")
    print("="*60)
    
    model = create_model(
        model_name=config.model_name,
        in_channels=config.in_channels,
        out_channels=config.out_channels,
        img_size=config.roi_size,
        feature_size=config.feature_size,
        use_checkpoint=config.use_checkpoint,
    )
    model = model.to(device)
    
    print_model_summary(model, model_name="SwinUNETR")
    
    # ==================== Loss Function ====================
    loss_fn = create_loss_function(
        loss_type=config.loss_type,
        include_background=config.include_background,
    )
    
    # ==================== Optimizer & Scheduler ====================
    optimizer = create_optimizer(model, config)
    scheduler = create_scheduler(optimizer, config, config.num_epochs)
    
    # ==================== WandB Setup ====================
    wandb_run = setup_wandb(config, model_type="augmented" if config.use_augmentation else "base")
    
    # ==================== Trainer Creation ====================
    trainer = create_trainer(
        model=model,
        optimizer=optimizer,
        loss_fn=loss_fn,
        device=device,
        scheduler=scheduler,
        use_amp=amp_dtype,
        accumulation_steps=config.accumulation_steps,
        max_grad_norm=config.max_grad_norm,
        use_wandb=config.use_wandb,
        wandb_run=wandb_run,
    )
    
    # ==================== Resume from Checkpoint (if specified) ====================
    start_epoch = 0
    if args.resume_from:
        from utils import load_checkpoint
        checkpoint_data = load_checkpoint(
            checkpoint_path=args.resume_from,
            model=model,
            optimizer=optimizer,
            device=device,
        )
        start_epoch = checkpoint_data.get("epoch", 0)
        print(f"Resuming from epoch {start_epoch}")
    
    # ==================== Training ====================
    print("\n" + "="*60)
    print("Starting Training")
    print("="*60 + "\n")
    
    history = trainer.train(
        train_loader=train_loader,
        val_loader=val_loader,
        num_epochs=config.num_epochs,
        checkpoint_dir=config.checkpoint_dir,
        val_interval=config.val_interval,
        checkpoint_interval=config.checkpoint_interval,
        start_epoch=start_epoch,
    )
    
    # ==================== Finalization ====================
    if wandb_run is not None:
        wandb_run.finish()
    
    print("\n✓ Training completed successfully!")
    print(f"Best model saved in: {config.checkpoint_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Train SwinUNETR for BraTS 2024 Brain Tumor Segmentation"
    )
    
    # Configuration presets
    parser.add_argument(
        "--config",
        type=str,
        default="base",
        choices=["base", "aug"],
        help="Training configuration preset (base or augmented)"
    )
    
    # Training parameters
    parser.add_argument("--epochs", type=int, help="Number of training epochs")
    parser.add_argument("--batch_size", type=int, help="Batch size per GPU")
    parser.add_argument("--learning_rate", type=float, help="Learning rate")
    
    # Paths
    parser.add_argument("--checkpoint_dir", type=str, help="Directory to save checkpoints")
    parser.add_argument("--resume_from", type=str, help="Path to checkpoint to resume from")
    
    # Logging
    parser.add_argument("--use_wandb", action="store_true", help="Enable WandB logging")
    
    args = parser.parse_args()
    
    main(args)
