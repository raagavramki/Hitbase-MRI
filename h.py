import torch
import numpy as np
from pathlib import Path

from data_handling import prepare_brats_data, create_data_loaders  # your real loaders
from models import create_model                                     # Swin-UNETR factory
from metrics import MetricsCalculator                               # identical metric code
from monai.inferers import sliding_window_inference
from monai.data import decollate_batch

# -------------------------------------------------------------
# CONFIG — update ONLY these if needed
# -------------------------------------------------------------
BEST_MODEL_PATH = r"/workspace/code/outputs/data_aug3/checkpoints/best_model.pth"
ROI_SIZE = (128, 128, 128)
OVERLAP = 0.5
FEATURE_SIZE = 48              # used in your training
IN_CHANNELS = 4
OUT_CHANNELS = 5               # background + 4 tumor classes
DEVICE = torch.device("cuda")

# -------------------------------------------------------------
# 1. Load VAL DATA exactly like training
# -------------------------------------------------------------
from data_handling import prepare_brats_data, create_data_loaders

ROI_SIZE = (128, 128, 128)

# 1. Load VAL DATA exactly like training
train_df, val_df = prepare_brats_data(
    data_roots=[
        "../data/training_data1_v2",
        "../data/training_data_additional",
    ],
    metadata_path=None,
    val_split=0.2,
    random_state=42,
)

# Convert to list[dict] as expected by create_data_loaders
train_subjects = train_df.to_dict("records")
val_subjects   = val_df.to_dict("records")

# 2. Create only the val_loader (we don't need train_loader here, but
#    create_data_loaders returns both, so we just ignore the first)
_, val_loader = create_data_loaders(
    train_subjects=train_subjects,
    val_subjects=val_subjects,
    batch_size=1,          # batch size for training (unused here)
    num_workers=2,
    cache_rate=0.0,
    augmented=True,        # match your aug run; doesn't affect val
    spacing=(1.0, 1.0, 1.0),
    roi_size=ROI_SIZE,
)

print(f"Validation batches: {len(val_loader)}")

# -------------------------------------------------------------
# 2. Recreate the model EXACTLY as in training
# -------------------------------------------------------------
model = create_model(
    model_name="swin_unetr",
    in_channels=IN_CHANNELS,
    out_channels=OUT_CHANNELS,
    feature_size=FEATURE_SIZE,
    use_checkpoint=False,
).to(DEVICE)

# Load checkpoint
ckpt = torch.load(BEST_MODEL_PATH, map_location=DEVICE)
if "model_state_dict" in ckpt:
    model.load_state_dict(ckpt["model_state_dict"])
else:
    model.load_state_dict(ckpt)

model.eval()
print("✓ Loaded best_model.pth")

# -------------------------------------------------------------
# 3. Metrics (Dice + HD95)
# -------------------------------------------------------------
metrics_calc = MetricsCalculator(include_background=False)
metrics_calc.reset()

all_hd95 = []
all_dice = []

# -------------------------------------------------------------
# 4. Validation loop (full sliding window inference)
# -------------------------------------------------------------
with torch.no_grad():
    for i, batch in enumerate(val_loader):
        images = batch["image"].to(DEVICE)
        labels = batch["seg"].to(DEVICE)

        # Full MONAI sliding window inference (identical to training)
        logits = sliding_window_inference(
            inputs=images,
            roi_size=ROI_SIZE,
            sw_batch_size=2,
            predictor=model,
            overlap=OVERLAP,
        )

        compute_hd = (i < 8)

        # Compute metrics
        metric_dict = metrics_calc(
            predictions=logits,
            targets=labels,
            compute_hausdorff=compute_hd,
        )

        all_dice.append(metric_dict["dice"])
        if compute_hd and "hausdorff95" in metric_dict:
            all_hd95.append(metric_dict["hausdorff95"])

# Aggregate like Trainer.validate
dice_res = metrics_calc.dice_metric.aggregate()
dice_tensor = dice_res[0] if isinstance(dice_res, tuple) else dice_res
dice_score = dice_tensor.mean().item()

hd95_score = float(np.mean(all_hd95)) if all_hd95 else float("nan")

print("Dice (trainer-style):", dice_score)
print("HD95 (first 8 cases):", hd95_score)

# Dice (trainer-style): 0.7730013132095337
# HD95 (first 8 cases): 3.4005855917930603