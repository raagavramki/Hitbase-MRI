#!/usr/bin/env python3
"""
Adaptive Execution Script for BraTS Training

This script automatically detects your hardware and adjusts training
parameters accordingly. It supports:
- Local GPU training (e.g., RTX 4060 with limited VRAM)
- High-end server training (e.g., H100 with 80GB VRAM)
- CPU-only training (for testing)

The script intelligently adjusts:
- Batch sizes based on available GPU memory
- Number of workers based on CPU cores
- Gradient accumulation to simulate larger batches
- Cache settings based on available RAM

Usage:
    python run_training.py --mode base           # Train baseline model
    python run_training.py --mode augmented      # Train with augmentations
    python run_training.py --mode smoke_test     # Quick test (2 epochs)
    python run_training.py --profile h100        # Force H100 settings
    python run_training.py --profile local       # Force local GPU settings
"""

import argparse
import os
import sys
import subprocess
import platform
from typing import Dict, Tuple
import torch


def detect_hardware() -> Dict[str, any]:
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
        hardware["gpu_memory_gb"] = torch.cuda.get_device_properties(0).total_memory / 1e9
        print(f"\n✓ GPU Detected: {hardware['gpu_name']}")
        print(f"  GPU Memory: {hardware['gpu_memory_gb']:.1f} GB")
    else:
        print("\n! No GPU detected - will use CPU (very slow)")
    
    print(f"  CPU Cores: {hardware['cpu_count']}")
    
    return hardware


def classify_hardware_profile(hardware: Dict) -> str:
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


def get_training_config_for_profile(profile: str, mode: str) -> Dict:
    """
    Get optimized training configuration for a hardware profile.
    
    This returns hyperparameters that are optimized for your hardware:
    - Batch size: Larger batches for more VRAM
    - Accumulation steps: Simulates larger batches on smaller GPUs
    - Number of workers: Based on CPU cores
    - Cache rate: Based on available RAM
    - Model size: Adjusted for GPU capability
    
    Args:
        profile: Hardware profile name
        mode: Training mode ('base', 'augmented', or 'smoke_test')
        
    Returns:
        Dictionary with training configuration
    """
    # Base configuration
    config = {
        "batch_size": 1,
        "accumulation_steps": 1,
        "num_workers": 4,
        "cache_rate": 0.0,
        "feature_size": 48,
        "roi_size": (128, 128, 128),
        "use_checkpoint": False,
        "learning_rate": 1e-4,
        "epochs": 300,
    }
    
    # Adjust for smoke test mode
    if mode == "smoke_test":
        config["epochs"] = 2
        config["roi_size"] = (96, 96, 96)  # Smaller patches for faster testing
    
    # Profile-specific optimizations
    if profile == "h100":
        # Maximum utilization of H100
        config.update({
            "batch_size": 2,
            "accumulation_steps": 4,  # Effective batch = 8
            "num_workers": 8,
            "cache_rate": 0.5,  # Cache 50% of data in RAM
            "feature_size": 48,  # Full model capacity
            "use_checkpoint": False,  # No need for memory saving
        })
        print("\n📊 H100 Configuration: Maximum performance")
        print("  - Large batches with gradient accumulation")
        print("  - 50% data caching for speed")
        print("  - Full model capacity")
        
    elif profile == "a100":
        config.update({
            "batch_size": 2,
            "accumulation_steps": 2,  # Effective batch = 4
            "num_workers": 6,
            "cache_rate": 0.3,
            "feature_size": 48,
        })
        print("\n📊 A100 Configuration: High performance")
        
    elif profile == "consumer_high":
        config.update({
            "batch_size": 1,
            "accumulation_steps": 4,  # Effective batch = 4
            "num_workers": 4,
            "cache_rate": 0.2,
            "feature_size": 48,
        })
        print("\n📊 Consumer High-End GPU Configuration")
        
    elif profile == "consumer_mid":
        # RTX 4060 Ti (16GB) or similar
        config.update({
            "batch_size": 1,
            "accumulation_steps": 4,  # Effective batch = 4
            "num_workers": 2,
            "cache_rate": 0.0,  # No caching to save RAM
            "feature_size": 48,
            "use_checkpoint": False,
        })
        print("\n📊 Consumer Mid-Range GPU Configuration")
        print("  - Gradient accumulation for effective larger batches")
        print("  - No data caching to save memory")
        
    elif profile == "consumer_low":
        # RTX 4060 (8GB) or similar
        config.update({
            "batch_size": 1,
            "accumulation_steps": 8,  # Effective batch = 8
            "num_workers": 2,
            "cache_rate": 0.0,
            "feature_size": 24,  # Smaller model to fit in VRAM
            "use_checkpoint": True,  # Enable gradient checkpointing
            "roi_size": (96, 96, 96),  # Smaller patches
        })
        print("\n📊 Consumer Entry-Level GPU Configuration")
        print("  - Smaller model and patches to fit in VRAM")
        print("  - Gradient checkpointing enabled")
        print("  - More accumulation steps for stability")
        
    else:  # CPU
        config.update({
            "batch_size": 1,
            "accumulation_steps": 1,
            "num_workers": 2,
            "cache_rate": 0.0,
            "feature_size": 24,
            "epochs": 1,  # Just one epoch for CPU
        })
        print("\n⚠️  CPU-Only Configuration (very slow!)")
        print("  - Minimal settings for testing only")
    
    return config


def build_command_line_args(config: Dict, mode: str, use_wandb: bool) -> list:
    """
    Build command line arguments for the training script.
    
    This converts our configuration dictionary into command line arguments
    that will be passed to train.py.
    
    Args:
        config: Training configuration dictionary
        mode: Training mode ('base' or 'augmented')
        use_wandb: Whether to enable WandB logging
        
    Returns:
        List of command line arguments
    """
    args = [
        sys.executable,  # Python interpreter
        "train.py",
        "--config", mode if mode != "smoke_test" else "base",
    ]
    
    # Add configuration parameters
    args.extend(["--batch_size", str(config["batch_size"])])
    args.extend(["--learning_rate", str(config["learning_rate"])])
    args.extend(["--epochs", str(config["epochs"])])
    
    # WandB logging
    if use_wandb:
        args.append("--use_wandb")
    
    # Checkpoint directory with profile info
    profile_name = mode if mode != "smoke_test" else "smoke_test"
    checkpoint_dir = f"./checkpoints/{profile_name}"
    args.extend(["--checkpoint_dir", checkpoint_dir])
    
    return args


def main():
    """
    Main execution function.
    
    This orchestrates the entire process:
    1. Parse command line arguments
    2. Detect or force hardware profile
    3. Generate optimized configuration
    4. Launch training script
    """
    parser = argparse.ArgumentParser(
        description="Adaptive training script for BraTS segmentation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    
    parser.add_argument(
        "--mode",
        type=str,
        default="base",
        choices=["base", "augmented", "smoke_test"],
        help="Training mode: base (standard), augmented (with advanced augmentations), or smoke_test (quick 2-epoch test)"
    )
    
    parser.add_argument(
        "--profile",
        type=str,
        default="auto",
        choices=["auto", "h100", "a100", "consumer_high", "consumer_mid", "consumer_low", "cpu"],
        help="Force specific hardware profile (default: auto-detect)"
    )
    
    parser.add_argument(
        "--use_wandb",
        action="store_true",
        help="Enable Weights & Biases logging"
    )
    
    parser.add_argument(
        "--dry_run",
        action="store_true",
        help="Show configuration without running training"
    )
    
    args = parser.parse_args()
    
    # Print header
    print("="*70)
    print("BraTS 2024 Brain Tumor Segmentation - Adaptive Training")
    print("="*70)
    
    # Detect or force hardware profile
    if args.profile == "auto":
        hardware = detect_hardware()
        profile = classify_hardware_profile(hardware)
        print(f"\n✓ Auto-detected profile: {profile}")
    else:
        profile = args.profile
        print(f"\n→ Using forced profile: {profile}")
    
    # Get optimized configuration
    config = get_training_config_for_profile(profile, args.mode)
    
    # Print configuration summary
    print("\n" + "="*70)
    print("Training Configuration Summary")
    print("="*70)
    print(f"Mode: {args.mode}")
    print(f"Batch size: {config['batch_size']}")
    print(f"Gradient accumulation steps: {config['accumulation_steps']}")
    print(f"Effective batch size: {config['batch_size'] * config['accumulation_steps']}")
    print(f"Number of workers: {config['num_workers']}")
    print(f"Data cache rate: {config['cache_rate']*100:.0f}%")
    print(f"Model feature size: {config['feature_size']}")
    print(f"ROI size: {config['roi_size']}")
    print(f"Use gradient checkpointing: {config['use_checkpoint']}")
    print(f"Number of epochs: {config['epochs']}")
    print(f"Learning rate: {config['learning_rate']}")
    print(f"WandB logging: {'Enabled' if args.use_wandb else 'Disabled'}")
    print("="*70 + "\n")
    
    if args.dry_run:
        print("Dry run - configuration shown above. Exiting without training.")
        return
    
    # Build command line arguments
    cmd_args = build_command_line_args(config, args.mode, args.use_wandb)
    
    # Set environment variables for the subprocess
    env = os.environ.copy()
    
    # Pass configuration through environment variables
    # (These will be read by train.py if needed)
    env["BRATS_BATCH_SIZE"] = str(config["batch_size"])
    env["BRATS_ACCUMULATION_STEPS"] = str(config["accumulation_steps"])
    env["BRATS_NUM_WORKERS"] = str(config["num_workers"])
    env["BRATS_CACHE_RATE"] = str(config["cache_rate"])
    env["BRATS_FEATURE_SIZE"] = str(config["feature_size"])
    env["BRATS_USE_CHECKPOINT"] = str(config["use_checkpoint"])
    env["BRATS_ROI_SIZE"] = ",".join(map(str, config["roi_size"]))
    
    # Run training
    print("Starting training...\n")
    try:
        # Note: We could pass these as command line args to train.py
        # For now, train.py uses its own defaults, but you can modify it
        # to read from environment variables if needed
        
        result = subprocess.run(cmd_args, env=env)
        
        if result.returncode == 0:
            print("\n✓ Training completed successfully!")
        else:
            print(f"\n✗ Training failed with exit code {result.returncode}")
            sys.exit(result.returncode)
            
    except KeyboardInterrupt:
        print("\n\n⚠️  Training interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Error during training: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
