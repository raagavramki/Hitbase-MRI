"""
Main Training Script for BraTS 2024 Brain Tumor Segmentation

This is the central script that brings together all components:
- Detects hardware and applies optimal settings automatically
- Initializes models, optimizers, and data loaders
- Configures Weights & Biases for experiment tracking
- Manages training configuration (hyperparameters, paths, etc.)
- Executes the training loop
- Supports both baseline and augmented training modes

This is the single entrypoint for training. It also holds hardware detection and the
per-hardware configuration profiles.

Usage:
    python train.py --config base           # Train with baseline transforms
    python train.py --config aug            # Train with augmented transforms
    python train.py --profile h100          # Force H100 settings
    python train.py --profile auto          # Auto-detect hardware (default)
    python train.py --resume_from checkpoint.pth  # Resume training
    python train.py --no_wandb              # Train without Weights & Biases logging
"""

import argparse
import os
import sys
import csv
import multiprocessing
from pathlib import Path
from typing import Optional, Any
import torch
import torch.optim as optim

# Configure multiprocessing for PyTorch DataLoader compatibility
# This must be set before creating any DataLoader
# 'spawn' is safer than 'fork' for CUDA operations in containers
if __name__ == "__main__":
    try:
        multiprocessing.set_start_method('spawn', force=True)
    except RuntimeError:
        # Start method already set, that's fine
        pass

# Optional: Weights & Biases for experiment tracking.
# Training runs without it; setup_wandb() prints a warning if logging was requested.
try:
    import wandb
    WANDB_AVAILABLE = True
except ImportError:
    WANDB_AVAILABLE = False

# Import our custom modules
from data_handling import prepare_brats_data, create_data_loaders
from models import create_model, print_model_summary
from losses import create_loss_function
from training import create_trainer
from logging_utils import EarlyStopping


# ========================================================================
# Hardware Detection
# ========================================================================

def detect_hardware() -> dict[str, any]:
    """
    Automatically detect system hardware capabilities.

    This function examines your system to determine:
    - GPU type and VRAM amount
    - CPU cores available
    - System RAM
    - Whether CUDA is available

    Returns:
        Dictionary with hardware information
    """
    hardware = {
        "has_cuda": torch.cuda.is_available(),
        "gpu_name": None,
        "gpu_memory_gb": 0,
        "cpu_count": os.cpu_count() or 4,
        "system_ram_gb": 16,  # Default assumption
    }

    if hardware["has_cuda"]:
        hardware["gpu_name"] = torch.cuda.get_device_name(0)
        hardware["gpu_memory_gb"] = (
            torch.cuda.get_device_properties(0).total_memory / 1e9
        )
        print(f"\n✓ GPU Detected: {hardware['gpu_name']}")
        print(f"  GPU Memory: {hardware['gpu_memory_gb']:.1f} GB")
    else:
        print("\n! No GPU detected - will use CPU (very slow)")

    print(f"  CPU Cores: {hardware['cpu_count']}")

    return hardware


def classify_hardware_profile(hardware: dict) -> str:
    """
    Classify hardware into predefined profiles.

    Profiles:
    - 'h100': High-end server (80GB+ VRAM)
    - 'a100': A100 server (40GB VRAM)
    - 'consumer_high': Consumer high-end (16-24GB VRAM, e.g., RTX 4090)
    - 'consumer_mid': Consumer mid-range (8-12GB VRAM, e.g., RTX 4060 Ti)
    - 'consumer_low': Consumer entry (4-8GB VRAM, e.g., RTX 4060)
    - 'cpu': CPU-only

    Args:
        hardware: Hardware information dict

    Returns:
        Profile name as string
    """
    if not hardware["has_cuda"]:
        return "cpu"

    vram_gb = hardware["gpu_memory_gb"]
    gpu_name = hardware["gpu_name"].lower()

    # Check for specific high-end GPUs
    if "h100" in gpu_name or vram_gb >= 70:
        return "h100"
    elif "a100" in gpu_name or (vram_gb >= 35 and vram_gb < 70):
        return "a100"
    elif vram_gb >= 16:
        return "consumer_high"
    elif vram_gb >= 8:
        return "consumer_mid"
    else:
        return "consumer_low"


def apply_hardware_profile(config: 'TrainingConfig', profile: str) -> None:
    """
    Apply hardware-specific optimizations to training configuration.

    This modifies the config in-place based on the detected hardware profile.

    Args:
        config: TrainingConfig object to modify
        profile: Hardware profile name
    """
    if profile == "h100":
        config.batch_size = 2
        config.accumulation_steps = 4
        config.num_workers = 8
        config.cache_rate = 0.0  # Disabled: CacheDataset causes "Too many open files" with multi-workers
        config.feature_size = 48
        config.use_checkpoint = False
        print("\n📊 H100 Configuration: Maximum performance")

    elif profile == "a100":
        config.batch_size = 2
        config.accumulation_steps = 2
        config.num_workers = 6
        config.cache_rate = 0.0  # Disabled: CacheDataset causes "Too many open files" with multi-workers
        config.feature_size = 48
        print("\n📊 A100 Configuration: High performance")

    elif profile == "consumer_high":
        config.batch_size = 1
        config.accumulation_steps = 4
        config.num_workers = 4
        config.cache_rate = 0.0  # Disabled: CacheDataset causes "Too many open files" with multi-workers
        config.feature_size = 48
        print("\n📊 Consumer High-End GPU Configuration")

    elif profile == "consumer_mid":
        config.batch_size = 1
        config.accumulation_steps = 4
        config.num_workers = 2
        config.cache_rate = 0.0
        config.feature_size = 48
        config.use_checkpoint = False
        print("\n📊 Consumer Mid-Range GPU Configuration")

    elif profile == "consumer_low":
        config.batch_size = 1
        config.accumulation_steps = 8
        config.num_workers = 2
        config.cache_rate = 0.0
        config.feature_size = 24
        config.use_checkpoint = True
        config.roi_size = (96, 96, 96)
        print("\n📊 Consumer Entry-Level GPU Configuration")

    else:  # CPU
        config.batch_size = 1
        config.accumulation_steps = 1
        config.num_workers = 2
        config.cache_rate = 0.0
        config.feature_size = 24
        config.num_epochs = 1
        print("\n⚠️  CPU-Only Configuration (very slow!)")

# ========================================================================
# End of Hardware Detection
# ========================================================================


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
        self.roi_size = (128, 128, 128)  # Patch size for training
        
        # ==================== Augmentation Configuration ====================
        self.use_augmentation = True  # Whether to use advanced augmentations
        
        # ==================== Loss Configuration ====================
        self.loss_type = "dice_ce"  # Combined Dice and Cross-Entropy loss
        self.include_background = False  # Exclude background from loss calculation
        
        # ==================== Optimization Configuration ====================
        self.optimizer_type = "adamw"  # Adam with weight decay
        self.scheduler_type = "cosine"  # Cosine annealing learning rate schedule
        self.warmup_epochs = 10  # Number of warmup epochs
        
        # ==================== Validation Configuration ====================
        self.val_interval = 1  # Validate every N epochs
        self.val_roi_size = (128, 128, 128)  # Sliding window size for validation
        self.val_overlap = 0.5  # Overlap ratio for sliding window

        # ==================== Metric Computation Configuration ====================
        # How often to compute HD95 (in validation epochs).
        # Example: 15 -> compute HD95 on epochs 15, 30, 45, ... and the last epoch.
        # Set <= 0 to compute HD95 on every validation epoch (old behavior).
        self.hd95_epoch_interval = 15

        # Limit how many validation batches we use for HD95 on a given epoch.
        # This drastically cuts cost. None = use all batches.
        self.hd95_max_batches = 8

        # ==================== Early Stopping Configuration ====================
        self.use_early_stopping = True  # Enable early stopping to save compute
        self.early_stopping_patience = 25  # Stop if no improvement for N epochs
        self.early_stopping_min_delta = 1e-4  # Minimum improvement (0.1% Dice)

        # ==================== Checkpointing Configuration ====================
        self.checkpoint_dir = "./checkpoints"
        self.checkpoint_interval = 10  # Save periodic checkpoint every N epochs (2-5 recommended)
        
        # ==================== Mixed Precision Configuration ====================
        self.use_amp = True  # Automatic Mixed Precision for faster training
        
        # ==================== WandB Configuration ====================
        self.use_wandb = True  # Enable Weights & Biases logging (--no_wandb turns it off)
        self.wandb_project = "Hitbase-MRI"
        self.experiment_name = None  # Will be auto-generated if None

        # ==================== GCS Configuration ====================
        self.use_gcs = False  # Enable GCS mode
        self.gcs_bucket = "brats-data"  # GCS bucket name
        self.gcs_train_prefix = "training/"
        self.gcs_val_prefix = "validation/"
        self.gcs_model_weights_prefix = "model_weights/"
        self.gcs_cache_dir = None  # Auto-detect optimal location
        self.gcs_prefetch_all = True  # Prefetch all data at startup

        # ==================== Vertex AI Configuration ====================
        self.vertex_ai_project = None  # Auto-detect from environment
        self.vertex_ai_location = "us-central1"
        self.use_vertex_ai = False  # Auto-detect
        self.vertex_ai_primary_metric = "val_dice"

    def to_dict(self) -> dict:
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
    if not config.use_wandb:
        print("WandB logging disabled")
        return None
    if not WANDB_AVAILABLE:
        print("Warning: wandb is not installed; continuing without Weights & Biases logging "
              "(`pip install wandb` to enable it, --no_wandb to silence this warning).")
        return None
    
    # Generate experiment name if not provided
    if config.experiment_name is None:
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        config.experiment_name = f"exp_{model_type}_{timestamp}"
    
    # Initialize WandB
    run = wandb.init(
        project=config.wandb_project,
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

def main(args):
    """
    Main training function that orchestrates the entire pipeline.

    This function:
    1. Detects hardware and applies optimal configuration
    2. Loads and prepares the data
    3. Creates the model, optimizer, and loss function
    4. Sets up WandB logging
    5. Initializes the trainer
    6. Executes the training loop
    7. Saves training history to CSV
    8. Saves the final model
    """
    # ==================== Configuration ====================
    config = TrainingConfig()

    # ==================== GCP Environment Detection ====================
    from gcs_handle import detect_gcp_environment, get_optimal_cache_dir

    gcp_env = detect_gcp_environment()

    if gcp_env["is_gcp"]:
        print("\n" + "="*60)
        print("GCP Environment Detected")
        print("="*60)
        print(f"Project: {gcp_env['project_id']}")
        print(f"Zone: {gcp_env['zone']}")
        print(f"Instance: {gcp_env['instance_name']}")
        print(f"Local SSD: {gcp_env['has_local_ssd']}")

        # Auto-enable GCS mode on GCP
        if not args.gcp:
            print("Auto-enabling GCS mode (running on GCP)")
            args.gcp = True

    # Detect Vertex AI
    from vertex_ai_utils import is_vertex_ai_environment, get_vertex_ai_metadata

    if is_vertex_ai_environment():
        vertex_metadata = get_vertex_ai_metadata()
        print("\n" + "="*60)
        print("Vertex AI Environment Detected")
        print("="*60)
        print(f"Job ID: {vertex_metadata['job_id']}")
        print(f"Trial ID: {vertex_metadata.get('trial_id', 'N/A')}")
        config.use_vertex_ai = True
        args.gcp = True  # Vertex AI requires GCS

    # ==================== Hardware Detection ====================
    if args.profile == "auto":
        hardware = detect_hardware()
        profile = classify_hardware_profile(hardware)
        print(f"\n✓ Auto-detected profile: {profile}")
    else:
        profile = args.profile
        print(f"\n→ Using forced profile: {profile}")

    # Apply hardware-specific optimizations
    apply_hardware_profile(config, profile)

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
    # --no_wandb wins over --use_wandb and over the default
    if args.no_wandb:
        config.use_wandb = False

    # Apply GCP/GCS arguments
    if args.gcp:
        config.use_gcs = True
    if args.gcs_bucket:
        config.gcs_bucket = args.gcs_bucket
    if args.gcs_cache_dir:
        config.gcs_cache_dir = args.gcs_cache_dir
    if args.vertex_ai:
        config.use_vertex_ai = True
    if args.vertex_ai_project:
        config.vertex_ai_project = args.vertex_ai_project

    # Print configuration
    print(config)

    # ==================== Device Setup ====================
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Using device: {device}")

    if device.type == "cuda":
        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True
        torch.backends.cudnn.benchmark = True
        print("✓ CUDA optimizations enabled: TF32 + cuDNN benchmark")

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

    # ==================== GCS Setup and Data Prefetch ====================
    gcs_handler = None
    if config.use_gcs:
        from gcs_handle import GCSDataHandler

        print("\n" + "="*60)
        print("GCS Configuration")
        print("="*60)

        # Auto-detect optimal cache directory
        if config.gcs_cache_dir is None:
            config.gcs_cache_dir = get_optimal_cache_dir()
            print(f"Auto-detected cache dir: {config.gcs_cache_dir}")

        gcs_handler = GCSDataHandler(
            bucket_name=config.gcs_bucket,
            train_prefix=config.gcs_train_prefix,
            val_prefix=config.gcs_val_prefix,
            cache_dir=config.gcs_cache_dir,
        )

        # Prefetch data
        if config.gcs_prefetch_all:
            print("\nPrefetching data from GCS...")
            train_ids = gcs_handler.list_patients("training")
            print(f"Found {len(train_ids)} training subjects")

            gcs_handler.download_all_subjects("training", train_ids)

            # Override data_roots to use cache
            config.data_roots = [str(Path(config.gcs_cache_dir) / "training")]
            print(f"✓ Using cached data at: {config.data_roots[0]}")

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

    # ==================== Early Stopping Setup ====================
    early_stopping = None
    if config.use_early_stopping:
        early_stopping = EarlyStopping(
            patience=config.early_stopping_patience,
            min_delta=config.early_stopping_min_delta,
            mode='max',
            verbose=True,
        )
        print(f"\n✓ Early stopping enabled:")
        print(f"  Patience: {config.early_stopping_patience} epochs")
        print(f"  Min delta: {config.early_stopping_min_delta} (0.1% Dice improvement)")
        print(f"  This will save significant compute time on H100!")

    # ==================== Vertex AI Callback Setup ====================
    vertex_callback = None
    if config.use_vertex_ai:
        from vertex_ai_utils import VertexAICallback
        vertex_callback = VertexAICallback(
            primary_metric=config.vertex_ai_primary_metric
        )
        print(f"\n✓ Vertex AI callback enabled")
        print(f"  Primary metric: {config.vertex_ai_primary_metric}")

    # ==================== Trainer Creation ====================
    trainer = create_trainer(
        model=model,
        optimizer=optimizer,
        loss_fn=loss_fn,
        device=device,
        scheduler=scheduler,
        use_amp=config.use_amp,
        amp_dtype=amp_dtype,
        accumulation_steps=config.accumulation_steps,
        max_grad_norm=config.max_grad_norm,
        use_wandb=config.use_wandb,
        wandb_run=wandb_run,
        hd95_epoch_interval=config.hd95_epoch_interval,
        hd95_max_batches=config.hd95_max_batches,
        gcs_handler=gcs_handler if config.use_gcs else None,
        gcs_checkpoint_prefix=config.gcs_model_weights_prefix if config.use_gcs else None,
        vertex_callback=vertex_callback,
    )
    
    # ==================== Resume from Checkpoint (if specified) ====================
    start_epoch = 0
    if args.resume_from:
        from logging_utils import load_checkpoint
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
        early_stopping=early_stopping,
    )

    # ==================== Save Training History to CSV ====================
    csv_path = os.path.join(config.checkpoint_dir, "training_history.csv")
    os.makedirs(config.checkpoint_dir, exist_ok=True)

    with open(csv_path, 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(['epoch', 'train_loss', 'val_loss', 'val_dice', 'val_hausdorff'])

        # Write data rows
        num_epochs_logged = len(history['train_losses'])
        for i in range(num_epochs_logged):
            epoch = start_epoch + i + 1
            train_loss = history['train_losses'][i]

            val_loss = history['val_losses'][i] if i < len(history['val_losses']) else ''
            val_dice = history['val_dice'][i] if i < len(history['val_dice']) else ''
            val_hausdorff = (
                history['val_hausdorff'][i]
                if 'val_hausdorff' in history and i < len(history['val_hausdorff'])
                else ''
            )

            writer.writerow([epoch, train_loss, val_loss, val_dice, val_hausdorff])

    print(f"\n✓ Training history saved to: {csv_path}")

    # Upload training history to GCS if enabled
    if config.use_gcs and gcs_handler is not None:
        try:
            gcs_csv_path = f"{config.gcs_model_weights_prefix}training_history.csv"
            gcs_handler.upload_file(csv_path, gcs_csv_path)
            print(f"✓ Uploaded training history to GCS: gs://{config.gcs_bucket}/{gcs_csv_path}")
        except Exception as e:
            print(f"⚠ Failed to upload training history to GCS: {e}")

    # ==================== Finalization ====================
    if wandb_run is not None:
        wandb_run.finish()

    print("\n✓ Training completed successfully!")
    print(f"Best model saved in: {config.checkpoint_dir}")
    if config.use_gcs:
        print(f"Checkpoints also uploaded to: gs://{config.gcs_bucket}/{config.gcs_model_weights_prefix}")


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

    # Hardware profile
    parser.add_argument(
        "--profile",
        type=str,
        default="auto",
        choices=[
            "auto", "h100", "a100",
            "consumer_high", "consumer_mid", "consumer_low", "cpu"
        ],
        help="Hardware profile (default: auto-detect)"
    )

    # Training parameters (override hardware profile defaults)
    parser.add_argument("--epochs", type=int, help="Number of training epochs")
    parser.add_argument("--batch_size", type=int, help="Batch size per GPU")
    parser.add_argument("--learning_rate", type=float, help="Learning rate")

    # Paths
    parser.add_argument(
        "--checkpoint_dir",
        type=str,
        help="Directory to save checkpoints"
    )
    parser.add_argument(
        "--resume_from",
        type=str,
        help="Path to checkpoint to resume from"
    )

    # Logging
    parser.add_argument(
        "--use_wandb",
        action="store_true",
        help="Enable WandB logging (already the default; kept for compatibility)"
    )
    parser.add_argument(
        "--no_wandb",
        action="store_true",
        help="Disable WandB logging (no account or login needed). "
             "WANDB_MODE=offline or WANDB_MODE=disabled are honoured as well."
    )

    # GCP/GCS flags
    parser.add_argument(
        "--gcp",
        action="store_true",
        help="Enable GCP Cloud Storage mode (auto-enabled when running on GCP VMs)"
    )
    parser.add_argument(
        "--gcs_bucket",
        type=str,
        help="GCS bucket name (default: brats-data)"
    )
    parser.add_argument(
        "--gcs_cache_dir",
        type=str,
        help="Override GCS cache directory (auto-detected on GCP VMs)"
    )

    # Vertex AI flags
    parser.add_argument(
        "--vertex_ai",
        action="store_true",
        help="Enable Vertex AI integration (auto-detected when running in Vertex AI)"
    )
    parser.add_argument(
        "--vertex_ai_project",
        type=str,
        help="GCP project ID for Vertex AI"
    )

    args = parser.parse_args()

    main(args)
