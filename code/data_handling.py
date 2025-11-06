"""
Data Handling for BraTS 2024 Brain Tumor Segmentation

This module does three main things:

1. Index BraTS-style directories into a pandas DataFrame
   - Finds T1, T1c, T2, FLAIR (T2-FLAIR) and segmentation masks
   - Produces rows like:
       {
         "subject_id": "BraTS-GLI-00005-100",
         "t1": "...-t1n.nii.gz",
         "t1c": "...-t1c.nii.gz",
         "t2w": "...-t2w.nii.gz",
         "t2f": "...-t2f.nii.gz",
         "seg": "...-seg.nii.gz",
         ...
       }

2. Split into train / val and optionally merge clinical metadata
3. Build MONAI DataLoaders with consistent transforms for
   - training / validation
   - inference (via get_base_transforms(mode="infer"))

Assumptions:
- Directory structure like:
    data_root/
      BraTS-GLI-00005-100/
        BraTS-GLI-00005-100-t1n.nii.gz
        BraTS-GLI-00005-100-t1c.nii.gz
        BraTS-GLI-00005-100-t2w.nii.gz
        BraTS-GLI-00005-100-t2f.nii.gz
        BraTS-GLI-00005-100-seg.nii.gz
"""

import os
import glob
import platform
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from monai.data import Dataset, CacheDataset, DataLoader
from monai.transforms import (
    Compose,
    LoadImaged,
    EnsureChannelFirstd,
    Orientationd,
    Spacingd,
    NormalizeIntensityd,
    RandFlipd,
    RandRotate90d,
    RandScaleIntensityd,
    RandShiftIntensityd,
    RandGaussianNoised,
    RandGaussianSmoothd,
    RandAdjustContrastd,
    RandSpatialCropd,
    EnsureTyped,
    ConcatItemsd,
)
import torch

# ---------------------------------------------------------------------
# DataLoader Configuration Utilities
# ---------------------------------------------------------------------


def _get_safe_dataloader_config(
    num_workers: int,
    pin_memory: Optional[bool] = None,
    persistent_workers: Optional[bool] = None,
    prefetch_factor: Optional[int] = None,
) -> dict:
    """
    Determine safe DataLoader configuration based on system capabilities.

    This function addresses common issues with PyTorch DataLoader on different systems:
    - Pin memory thread crashes on H100/containerized environments
    - Multiprocessing file descriptor limits
    - Optimal prefetching for throughput

    Args:
        num_workers: Number of data loading workers requested
        pin_memory: If None, auto-detect safe setting; otherwise use specified value
        persistent_workers: If None, auto-decide based on num_workers; otherwise use specified
        prefetch_factor: If None, choose optimal default; otherwise use specified

    Returns:
        Dict with keys: pin_memory, persistent_workers, prefetch_factor, num_workers
    """
    has_cuda = torch.cuda.is_available()
    is_linux = platform.system() == "Linux"

    # Auto-detect pin_memory safety
    if pin_memory is None:
        if not has_cuda:
            # No CUDA, pin_memory is useless
            pin_memory = False
        elif num_workers == 0:
            # Single-threaded loading works fine with pin_memory
            pin_memory = True
        else:
            # Multi-worker + CUDA: try to detect if we're in a risky environment
            # Common issue: containerized environments, shared filesystems, H100 clusters
            try:
                # Test if we can create a small DataLoader with pin_memory
                # This is a heuristic - if environment variables suggest containerization,
                # disable pin_memory by default
                in_container = (
                    os.path.exists("/.dockerenv")
                    or os.path.exists("/run/.containerenv")
                    or os.getenv("KUBERNETES_SERVICE_HOST") is not None
                    or os.path.exists("/workspace")  # Common in Docker/RunPod environments
                )

                if in_container or num_workers > 0:
                    # CRITICAL FIX for H100/containerized environments:
                    # Always disable pin_memory when using multi-worker DataLoaders
                    # The file descriptor sharing issue is very common in:
                    # - Docker containers
                    # - Kubernetes pods
                    # - Cloud GPU instances (RunPod, Lambda Labs, etc.)
                    print(
                        "[data_handling] Multi-worker DataLoader detected. "
                        "Disabling pin_memory to avoid 'received 0 items of ancdata' error."
                    )
                    pin_memory = False
                else:
                    # Enable pin_memory but warn user it can be disabled if issues occur
                    pin_memory = True
                    print(
                        "[data_handling] Enabling pin_memory. "
                        "If you see 'Pin memory thread exited unexpectedly', "
                        "disable via pin_memory=False."
                    )
            except Exception:
                # Safe default: disable pin_memory for multi-worker scenarios
                pin_memory = False
                print(
                    "[data_handling] Could not verify pin_memory safety. "
                    "Disabling to prevent crashes. Override with pin_memory=True if needed."
                )

    # Auto-configure persistent_workers
    if persistent_workers is None:
        # Only use persistent workers if we have multiple workers
        # This keeps workers alive between epochs (more efficient)
        persistent_workers = num_workers > 0

    # Auto-configure prefetch_factor
    if prefetch_factor is None:
        if num_workers == 0:
            # No prefetching in single-threaded mode
            prefetch_factor = None  # PyTorch will ignore this
        elif num_workers <= 2:
            # Low worker count: moderate prefetch
            prefetch_factor = 2
        else:
            # Higher worker count: can afford more prefetch for throughput
            # Balance: more prefetch = more memory, but better GPU utilization
            prefetch_factor = 4

    # Safety check: ensure num_workers doesn't exceed reasonable bounds
    max_workers = os.cpu_count() or 4
    if num_workers > max_workers:
        print(
            f"[data_handling] WARNING: num_workers={num_workers} exceeds CPU count "
            f"({max_workers}). This may cause resource contention."
        )

    config = {
        "pin_memory": pin_memory,
        "persistent_workers": persistent_workers if num_workers > 0 else False,
        "prefetch_factor": prefetch_factor if num_workers > 0 else None,
        "num_workers": num_workers,
    }

    return config


# ---------------------------------------------------------------------
# Indexing utilities
# ---------------------------------------------------------------------


def _build_subject_row(
    base_path: str,
) -> Optional[dict[str, str]]:
    """
    Given a path like ".../BraTS-GLI-00005-100/BraTS-GLI-00005-100-t1n.nii.gz",
    construct paths for all modalities and seg.

    Returns None if required files are missing.
    """
    base_path = str(base_path)
    # Strip suffix "-t1n.nii.gz"
    if base_path.endswith("-t1n.nii.gz"):
        prefix = base_path[: -len("-t1n.nii.gz")]
    else:
        # Unexpected naming – skip
        return None

    subject_id = os.path.basename(prefix)

    t1 = prefix + "-t1n.nii.gz"
    t1c = prefix + "-t1c.nii.gz"
    t2w = prefix + "-t2w.nii.gz"
    t2f = prefix + "-t2f.nii.gz"
    seg = prefix + "-seg.nii.gz"

    required = [t1, t1c, t2w, t2f]
    if not all(os.path.exists(p) for p in required):
        return None

    row = {
        "subject_id": subject_id,
        "t1": t1,
        "t1c": t1c,
        "t2w": t2w,
        "t2f": t2f,
    }

    if os.path.exists(seg):
        row["seg"] = seg

    return row


def index_subjects(
    data_root: str,
    require_seg: bool = True,
) -> pd.DataFrame:
    """
    Index a single BraTS-style directory.

    Args:
        data_root: Path to directory that contains subject folders.
        require_seg: If True, only keep cases where seg mask exists.

    Returns:
        DataFrame with one row per subject.
    """
    data_root = str(data_root)
    t1_pattern = os.path.join(data_root, "*", "*-t1n.nii.gz")
    candidates = glob.glob(t1_pattern)

    rows: list[dict[str, str]] = []

    for t1_path in sorted(candidates):
        row = _build_subject_row(t1_path)
        if row is None:
            continue

        if require_seg and "seg" not in row:
            continue

        rows.append(row)

    df = pd.DataFrame(rows)
    if df.empty:
        print(f"[data_handling] No subjects found in {data_root}")
    else:
        print(
            f"[data_handling] Indexed {len(df)} subjects from "
            f"{data_root} (require_seg={require_seg})"
        )
    return df


def prepare_brats_data(
    data_roots: list[str],
    metadata_path: Optional[str] = None,
    val_split: float = 0.2,
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Index multiple BraTS roots and split into train / val.

    Args:
        data_roots: List of root dirs (e.g. training_data1_v2, training_data_additional).
        metadata_path: Optional CSV with clinical labels (glioma type, etc.).
        val_split: Fraction for validation.
        random_state: Seed for splitting.

    Returns:
        train_df, val_df
    """
    dfs = []
    for root in data_roots:
        if not os.path.isdir(root):
            print(f"[data_handling] WARNING: data root not found: {root}")
            continue
        dfs.append(index_subjects(root, require_seg=True))

    if not dfs:
        raise RuntimeError("No data found in any of the provided roots.")

    all_df = pd.concat(dfs, ignore_index=True)

    # Optional: merge metadata if available
    if metadata_path is not None and os.path.exists(metadata_path):
        try:
            meta = pd.read_csv(metadata_path)
            # Try to find an ID column that matches subject_id
            join_col = None
            for cand in ["subject_id", "BraTS_2024_subject_ID", "Brats_subject_id"]:
                if cand in meta.columns:
                    join_col = cand
                    break

            if join_col is not None:
                meta = meta.rename(columns={join_col: "subject_id"})
                all_df = all_df.merge(meta, on="subject_id", how="left")
                print(
                    f"[data_handling] Merged metadata from {metadata_path} "
                    f"on column '{join_col}'"
                )
            else:
                print(
                    f"[data_handling] Metadata found at {metadata_path}, "
                    "but no matching ID column – skipping merge."
                )
        except Exception as e:
            print(f"[data_handling] Failed to merge metadata: {e}")

    stratify_col = all_df["glioma_type"] if "glioma_type" in all_df.columns else None

    train_df, val_df = train_test_split(
        all_df,
        test_size=val_split,
        random_state=random_state,
        stratify=stratify_col,
    )

    print(
        f"[data_handling] Split into {len(train_df)} train / {len(val_df)} val "
        f"({val_split*100:.0f}% val)"
    )

    return train_df.reset_index(drop=True), val_df.reset_index(drop=True)

# ---------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------

def _cast_seg(x):
    """
    Cast segmentation array to int64 labels.

    MONAI / PyTorch expect integer label maps for segmentation, so we
    enforce that here before converting to tensors.
    """
    return x.astype(np.int64)

# ---------------------------------------------------------------------
# Transforms
# ---------------------------------------------------------------------


def get_base_transforms(
    spacing: tuple[float, float, float] = (1.0, 1.0, 1.0),
    roi_size: tuple[int, int, int] = (128, 128, 128),
    mode: str = "train",
    augmented: bool = False,
) -> Compose:
    """
    Core MONAI transform pipeline.

    Args:
        spacing: Target voxel spacing in mm.
        roi_size: Patch size (used for train/val). For inference this only informs
                  sliding window and is not used for cropping here.
        mode: "train", "val", or "infer".
        augmented: If True and mode == "train", enable stronger augmentations.

    Returns:
        MONAI Compose transform.
    """
    assert mode in {"train", "val", "infer"}

    image_keys = ["t1", "t1c", "t2w", "t2f"]
    has_seg = mode in {"train", "val"}
    all_keys = image_keys + (["seg"] if has_seg else [])

    xforms: list = []

    # Load and basic geometry
    xforms += [
        LoadImaged(keys=all_keys),
        EnsureChannelFirstd(keys=all_keys),
        Orientationd(keys=all_keys, 
                     axcodes="RAS", 
                    #  labels=(('L', 'R'), ('P', 'A'), ('I', 'S'))
                     labels=None
                     )
    ]

    if spacing is not None:
        # Use linear interp for images, nearest for labels
        modes = ["bilinear"] * len(image_keys)
        if has_seg:
            modes.append("nearest")
        xforms.append(
            Spacingd(
                keys=all_keys,
                pixdim=spacing,
                mode=modes,
            )
        )

    # Intensity normalization for images only
    xforms.append(
        NormalizeIntensityd(
            keys=image_keys,
            nonzero=True,
            channel_wise=True,
        )
    )

    # Stack modalities into single "image" tensor: (4, D, H, W)
    xforms.append(
        ConcatItemsd(
            keys=image_keys,
            name="image",
            dim=0,
        )
    )

    if has_seg:
        from monai.transforms import Lambdad

        # _cast_seg is now a top-level function (pickle-safe)
        xforms.append(Lambdad(keys="seg", func=_cast_seg))


    # Spatial crops & augmentation
    if mode in {"train", "val"}:
        # Random crop around volume
        xforms.append(
            RandSpatialCropd(
                keys=["image", "seg"],
                roi_size=roi_size,
                random_center=True,
                random_size=False,
            )
        )

        if mode == "train":
            # Light geometric + intensity aug (nnU-Net style)
            xforms += [
                RandFlipd(keys=["image", "seg"], prob=0.5, spatial_axis=0),
                RandFlipd(keys=["image", "seg"], prob=0.5, spatial_axis=1),
                RandFlipd(keys=["image", "seg"], prob=0.5, spatial_axis=2),
                RandRotate90d(keys=["image", "seg"], prob=0.5, max_k=3),
                RandScaleIntensityd(keys="image", factors=0.1, prob=0.5),
                RandShiftIntensityd(keys="image", offsets=0.1, prob=0.5),
            ]

            if augmented:
                # Stronger augmentations inspired by nnU-Net / RC augmentations
                xforms += [
                    RandGaussianNoised(keys="image", prob=0.2, mean=0.0, std=0.01),
                    RandGaussianSmoothd(keys="image", prob=0.2),
                    RandAdjustContrastd(keys="image", prob=0.3, gamma=(0.7, 1.5)),
                ]

    # Final type conversion
    xforms.append(EnsureTyped(keys=["image"] + (["seg"] if has_seg else [])))

    return Compose(xforms)


# ---------------------------------------------------------------------
# DataLoaders
# ---------------------------------------------------------------------


def create_data_loaders(
    train_subjects: list[dict],
    val_subjects: list[dict],
    batch_size: int = 1,
    num_workers: int = 4,
    cache_rate: float = 0.0,
    augmented: bool = False,
    spacing: tuple[float, float, float] = (1.0, 1.0, 1.0),
    roi_size: tuple[int, int, int] = (128, 128, 128),
    pin_memory: Optional[bool] = None,
    persistent_workers: Optional[bool] = None,
    prefetch_factor: Optional[int] = None,
) -> tuple[DataLoader, DataLoader]:
    """
    Create MONAI DataLoaders for training and validation with robust defaults.

    Args:
        train_subjects: List[dict] from train_df.to_dict("records")
        val_subjects:   List[dict] from val_df.to_dict("records")
        batch_size:     Per-GPU batch size.
        num_workers:    DataLoader workers.
        cache_rate:     0.0 = no caching; >0 uses CacheDataset with given rate.
        augmented:      Whether to use advanced augmentations for training.
        spacing:        Target voxel spacing.
        roi_size:       Patch size.
        pin_memory:     Use pinned memory for faster GPU transfer. If None, auto-detect
                        safe setting based on environment (recommended). Set False if you
                        encounter "Pin memory thread exited unexpectedly" errors.
        persistent_workers: Keep workers alive between epochs. If None, auto-enable when
                        num_workers > 0 (recommended for efficiency).
        prefetch_factor: Number of batches to prefetch per worker. If None, auto-select
                        based on num_workers (2-4 batches, recommended).

    Returns:
        (train_loader, val_loader)
    """
    train_transform = get_base_transforms(
        spacing=spacing,
        roi_size=roi_size,
        mode="train",
        augmented=augmented,
    )
    val_transform = get_base_transforms(
        spacing=spacing,
        roi_size=roi_size,
        mode="val",
        augmented=False,
    )

    # Get safe DataLoader configuration
    loader_config = _get_safe_dataloader_config(
        num_workers=num_workers,
        pin_memory=pin_memory,
        persistent_workers=persistent_workers,
        prefetch_factor=prefetch_factor,
    )

    print(
        f"[data_handling] DataLoader config: "
        f"num_workers={loader_config['num_workers']}, "
        f"pin_memory={loader_config['pin_memory']}, "
        f"persistent_workers={loader_config['persistent_workers']}, "
        f"prefetch_factor={loader_config['prefetch_factor']}"
    )

    # Determine whether to use CacheDataset
    # NOTE: CacheDataset is disabled by default in hardware profiles due to
    # "Too many open files" issues in containerized environments with multi-workers.
    # Only enable if explicitly requested AND using single-threaded loading.
    use_cache = cache_rate > 0.0

    if use_cache and num_workers > 0:
        print(
            f"[data_handling] WARNING: CacheDataset with cache_rate={cache_rate} is not recommended "
            f"with num_workers={num_workers} in containerized environments. "
            f"This can cause 'Too many open files' errors. "
            f"Using standard Dataset instead for stability."
        )
        use_cache = False

    if use_cache:
        TrainDatasetCls = CacheDataset
        ValDatasetCls = CacheDataset
        print(
            f"[data_handling] Using CacheDataset with cache_rate={cache_rate:.2f}"
        )

        train_ds = TrainDatasetCls(
            data=train_subjects,
            transform=train_transform,
            cache_rate=cache_rate,
            num_workers=num_workers,
        )
        val_ds = ValDatasetCls(
            data=val_subjects,
            transform=val_transform,
            cache_rate=cache_rate,
            num_workers=num_workers,
        )
    else:
        TrainDatasetCls = Dataset
        ValDatasetCls = Dataset
        print("[data_handling] Using standard Dataset (no caching)")

        train_ds = TrainDatasetCls(
            data=train_subjects,
            transform=train_transform,
        )
        val_ds = ValDatasetCls(
            data=val_subjects,
            transform=val_transform,
        )

    # Build DataLoader kwargs with robust configuration
    train_loader_kwargs = {
        "batch_size": batch_size,
        "shuffle": True,
        "num_workers": loader_config["num_workers"],
        "pin_memory": loader_config["pin_memory"],
    }

    val_loader_kwargs = {
        "batch_size": 1,
        "shuffle": False,
        "num_workers": loader_config["num_workers"],
        "pin_memory": loader_config["pin_memory"],
    }

    # Add persistent_workers and prefetch_factor only if num_workers > 0
    if loader_config["num_workers"] > 0:
        train_loader_kwargs["persistent_workers"] = loader_config["persistent_workers"]
        val_loader_kwargs["persistent_workers"] = loader_config["persistent_workers"]

        if loader_config["prefetch_factor"] is not None:
            train_loader_kwargs["prefetch_factor"] = loader_config["prefetch_factor"]
            val_loader_kwargs["prefetch_factor"] = loader_config["prefetch_factor"]

    train_loader = DataLoader(train_ds, **train_loader_kwargs)
    val_loader = DataLoader(val_ds, **val_loader_kwargs)

    return train_loader, val_loader
