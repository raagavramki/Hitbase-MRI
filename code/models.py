"""
Model Definitions for BraTS 2024 Brain Tumor Segmentation

This module wraps the MONAI SwinUNETR implementation and provides:

- create_model(): factory for SwinUNETR (and easy extension for others)
- print_model_summary(): quick parameter / memory summary
- get_model_for_inference(): load a trained checkpoint for inference

These functions are used by:
- train.py (create_model, print_model_summary)
- inference.py (get_model_for_inference)
"""

from typing import Tuple, Dict, Any

import torch
import torch.nn as nn
from monai.networks.nets import SwinUNETR


# ---------------------------------------------------------------------
# Model factory
# ---------------------------------------------------------------------

def create_model(
    model_name: str,
    in_channels: int,
    out_channels: int,
    img_size: Tuple[int, int, int] = (128, 128, 128),  # kept for config, not used
    feature_size: int = 48,
    use_checkpoint: bool = False,
) -> nn.Module:
    """
    Create the segmentation model.

    Matches the official MONAI swin_unetr_brats21_segmentation_3d notebook API:
        SwinUNETR(
            in_channels=4,
            out_channels=3,
            feature_size=48,
            drop_rate=0.0,
            attn_drop_rate=0.0,
            dropout_path_rate=0.0,
            use_checkpoint=True,
        )
    """
    model_name = model_name.lower()

    if model_name == "swin_unetr":
        model = SwinUNETR(
            in_channels=in_channels,
            out_channels=out_channels,
            feature_size=feature_size,
            drop_rate=0.0,
            attn_drop_rate=0.0,
            dropout_path_rate=0.0,
            use_checkpoint=use_checkpoint,
        )
    else:
        raise ValueError(f"Unknown model_name: {model_name}")

    return model

# ---------------------------------------------------------------------
# Pretty-print summary
# ---------------------------------------------------------------------


def print_model_summary(model: nn.Module, model_name: str = "Model") -> None:
    """
    Print a lightweight summary of the model.

    Avoids heavy dependencies like torchsummary; just reports:
    - total parameters
    - trainable parameters
    """
    num_params = sum(p.numel() for p in model.parameters())
    num_trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)

    print(f"\n{model_name} Summary")
    print("=" * 60)
    print(model.__class__.__name__)
    print(f"Total parameters:     {num_params:,}")
    print(f"Trainable parameters: {num_trainable:,}")
    print("=" * 60 + "\n")


# ---------------------------------------------------------------------
# Inference helper
# ---------------------------------------------------------------------


def _load_state_dict_flex(
    model: nn.Module,
    checkpoint: Dict[str, Any],
) -> None:
    """
    Robustly load state dict from different checkpoint formats.
    """
    if "model_state_dict" in checkpoint:
        state_dict = checkpoint["model_state_dict"]
    elif "state_dict" in checkpoint:
        state_dict = checkpoint["state_dict"]
    else:
        # Assume checkpoint itself is a state dict
        state_dict = checkpoint

    # Strip possible "module." prefixes from DataParallel / DDP
    new_state_dict = {}
    for k, v in state_dict.items():
        if k.startswith("module."):
            new_state_dict[k[len("module.") :]] = v
        else:
            new_state_dict[k] = v

    model.load_state_dict(new_state_dict)


def get_model_for_inference(
    checkpoint_path: str,
    device: torch.device,
    model_name: str = "swin_unetr",
    img_size: Tuple[int, int, int] = (128, 128, 128),
    feature_size: int = 48,
    in_channels: int = 4,
    out_channels: int = 5,
) -> nn.Module:
    """
    Load a trained model from checkpoint for inference.

    Args:
        checkpoint_path: Path to .pth checkpoint file.
        device: torch.device to put model on.
        model_name: Architecture name (matches create_model).
        img_size: ROI size used during training.
        feature_size: Feature size used during training.
        in_channels: Input channels (default 4 for BraTS).
        out_channels: Output classes (default 5 for BraTS 2024).

    Returns:
        Model in eval() mode on correct device.
    """
    # Build model exactly as in training
    model = create_model(
        model_name=model_name,
        in_channels=in_channels,
        out_channels=out_channels,
        img_size=img_size,
        feature_size=feature_size,
        use_checkpoint=False,  # not needed for inference
    )

    ckpt = torch.load(checkpoint_path, map_location=device)
    _load_state_dict_flex(model, ckpt)

    model.to(device)
    model.eval()
    return model