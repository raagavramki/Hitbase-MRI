## Code Overview (Swin UNETR training + inference)

This is a concise map of each Python file, key functions with inputs/outputs, and how they connect for a stable Swin-UNETR training loop. Key arguments that matter for stability and memory are called out under each section.

---

### 1. `run_training.py` (Launcher / hardware-aware presets)

- Purpose: Detect hardware, choose a profile, build CLI args, set env overrides, and launch `train.py`.
- Key functions:
  - `detect_hardware()` → Dict: CUDA availability, `gpu_name`, `gpu_memory_gb`, CPU cores.
  - `classify_hardware_profile(hardware)` → str: one of `h100 | a100 | consumer_high | consumer_mid | consumer_low | cpu`.
  - `get_training_config_for_profile(profile, mode)` → Dict: tuned `batch_size`, `accumulation_steps`, `num_workers`, `cache_rate`, `feature_size`, `roi_size`, `use_checkpoint`, `epochs`, `learning_rate`.
  - `build_command_line_args(config, mode, use_wandb)` → list[str]: CLI args for `train.py`.
  - `main()` → None: orchestrates, exports env vars like `BRATS_*`, then `subprocess.run` to `train.py`.
- Important arguments for stability/memory:
  - `batch_size` + `accumulation_steps` (effective batch size), `roi_size`, `feature_size`, `use_checkpoint` (gradient checkpointing), `num_workers`, `cache_rate`.

---

### 2. `train.py` (Conductor / end-to-end orchestration)

- Purpose: Central entry for training. Builds config, data, model, optimizer/scheduler, trainer; starts training.
- Key elements:
  - `TrainingConfig`: central defaults for data/model/training/validation/AMP/W&B.
  - Env overrides: reads `BRATS_*` to override `batch_size`, `accumulation_steps`, `num_workers`, `cache_rate`, `feature_size`, `use_checkpoint`, `roi_size` (+ syncs `val_roi_size`).
  - Data: `prepare_brats_data(...)` → train/val DataFrames, then `create_data_loaders(...)` → PyTorch `DataLoader`s.
  - Model: `create_model(...)` (SwinUNETR) + `print_model_summary(...)`.
  - Loss: `create_loss_function(loss_type, include_background)` (Dice/Dice+CE).
  - Optimizer/Scheduler: `create_optimizer(...)` (AdamW default), `create_scheduler(...)` (cosine w/ warmup).
  - Trainer: `create_trainer(...)` and `trainer.train(...)`.
- Device + AMP: Chooses `bf16` if supported, else `fp16`; falls back to `fp32` on CPU.
- Important arguments:
  - `batch_size`, `accumulation_steps`, `learning_rate`, `weight_decay`, `max_grad_norm`, `num_epochs`.
  - Data: `num_workers`, `cache_rate`, `spacing`, `roi_size`.
  - Model: `feature_size`, `use_checkpoint`.
  - Validation: `val_interval`, `val_roi_size`, `val_overlap`, `checkpoint_interval`.

---

### 3. `training.py` (Engine / epoch + validation loops)

- Purpose: Implements the core training engine with mixed precision, gradient accumulation, validation with sliding window, and checkpointing.
- `Trainer`:
  - `__init__(model, optimizer, loss_fn, device, scheduler=None, scaler=None, accumulation_steps=1, max_grad_norm=None, use_wandb=False, wandb_run=None, amp_dtype=torch.float16)` → None.
  - `train_epoch(train_loader, epoch)` → Dict: averages loss, updates optimizer with AMP + accumulation + clipping.
  - `validate(val_loader, epoch, roi_size=(128,128,128), overlap=0.5)` → Dict: `val_loss`, `val_dice` using MONAI `sliding_window_inference` and `MetricsCalculator`.
  - `train(train_loader, val_loader, num_epochs, checkpoint_dir, val_interval=1, checkpoint_interval=10, start_epoch=0)` → Dict history and saves best/final checkpoints.
- Important arguments:
  - `amp_dtype` (bf16/fp16), `accumulation_steps`, `max_grad_norm` (stability), `val_interval`, `checkpoint_interval`.
  - Validation uses `sw_batch_size=1` for memory safety.

---

### 4. `data_handling.py` (Data indexing, transforms, and loaders)

- Purpose: Index BraTS folders, optional metadata merge, split train/val, and build MONAI transforms + DataLoaders.
- Key functions:
  - `prepare_brats_data(data_roots, metadata_path=None, val_split=0.2, random_state=42)` → `(train_df, val_df)`.
  - `_cast_seg(x)` → `np.int64` labels for seg.
  - `get_base_transforms(spacing=(1,1,1), roi_size=(128,128,128), mode='train'|'val'|'infer', augmented=False)` → `Compose`: load, orient, resample, normalize, concat 4 modalities into `image`; random crops; optional aug.
  - `create_data_loaders(train_subjects, val_subjects, batch_size, num_workers, cache_rate, augmented, spacing, roi_size)` → `(train_loader, val_loader)` using `Dataset` or `CacheDataset`.
- Important arguments:
  - `spacing`, `roi_size` (must align with model and sliding window), `augmented` (strengthens train-time aug), `cache_rate`, `num_workers`, `batch_size`.

---

### 5. `models.py` (Model factory + summary + inference loader)

- Purpose: Wrap MONAI `SwinUNETR` creation and provide flexible checkpoint loading.
- Key functions:
  - `create_model(model_name, in_channels, out_channels, img_size, feature_size, use_checkpoint)` → `nn.Module` (SwinUNETR).
  - `print_model_summary(model, model_name='SwinUNETR')` → None.
  - `get_model_for_inference(checkpoint_path, device, model_name, img_size, feature_size, in_channels=4, out_channels=5)` → eval-mode model on device.
- Important arguments:
  - `feature_size` (capacity/memory), `use_checkpoint` (memory vs speed), `out_channels=5` for BraTS 2024 labels.

---

### 6. `utils.py` (Losses, metrics, checkpointing, misc.)

- Purpose: Provide training-critical utilities.
- Highlights:
  - `CombinedLoss` (Dice + CE) and `create_loss_function(loss_type='dice_ce', include_background=False)`.
  - `MetricsCalculator(include_background=False)` with `__call__(pred, target, compute_hausdorff=False)`; uses MONAI `DiceMetric` (and optional Hausdorff95).
  - Checkpoint I/O: `save_checkpoint(...)`, `load_checkpoint(...)`.
  - Helpers: `get_lr`, `format_time`, `compute_class_weights`, `save_metrics_to_json`.
- Important arguments:
  - `include_background=False` (common BraTS setting), `lambda_dice`/`lambda_ce` weights, optional Hausdorff (compute cost).

---

### 7. `inference.py` (Prediction on new scans)

- Purpose: Load a trained checkpoint and run sliding-window inference on new subjects, then save `nii.gz` segmentations.
- `BraTSInference`:
  - `__init__(checkpoint_path, device, model_name='swin_unetr', roi_size=(128,128,128), overlap=0.5, feature_size=48)`.
  - `preprocess_subject(subject_dict, spacing=(1,1,1))` → dict using training-consistent transforms.
  - `predict_single(image, use_tta=False)` → `np.ndarray` labels via `sliding_window_inference`.
  - `predict_subjects(subjects, output_dir, use_tta=False, post_process=True, spacing=(1,1,1))` → saves NIfTI; optional post-processing via `post_process_predictions`.
  - Convenience: `run_inference_from_checkpoint(checkpoint_path, data_dir, output_dir, device=None, use_tta=False, batch_mode=True)`.
- Important arguments:
  - `roi_size` and `overlap` (accuracy vs memory/speed), `use_tta` (robustness), `feature_size`.

---

### How it ties together

1) User runs `run_training.py` with a mode/profile. It detects hardware, picks tuned settings, exports `BRATS_*` env vars, and launches `train.py` with CLI args.
2) `train.py` builds `TrainingConfig`, applies env/CLI overrides, sets device and AMP (bf16/fp16), prepares data loaders from `data_handling.py`.
3) `train.py` creates the Swin-UNETR via `models.create_model`, loss via `utils.create_loss_function`, optimizer/scheduler, then a `Trainer` via `training.create_trainer` and starts `trainer.train()`.
4) `Trainer` performs AMP training with gradient accumulation, clipping, periodic validation (sliding window), and checkpointing; `utils.MetricsCalculator` computes Dice.
5) After training, `inference.py` loads the checkpoint with consistent preprocessing and generates NIfTI segmentations.

---

### Key arguments for stable Swin-UNETR training (quick list)
- Data: `roi_size`, `spacing`, `augmented`, `cache_rate`, `num_workers`.
- Model: `feature_size`, `use_checkpoint` (enable on low VRAM), `out_channels`.
- Training: `batch_size`, `accumulation_steps` (scale effective batch), `learning_rate`, `weight_decay`, `max_grad_norm`, `num_epochs`, `use_amp`/`amp_dtype`.
- Validation: `val_interval`, `val_roi_size`, `val_overlap`, `checkpoint_interval`.

These are auto-tuned by `run_training.py` profiles but can be overridden via CLI or env.