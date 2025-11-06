# Project Assistant Rules
You are the coding assistant for this repository. Follow the rules below when modifying or creating files.

## Project Purpose
This repository implements a full training + inference pipeline for MRI tumor segmentation (Swin-UNETR). The downstream goal is to deploy an OHIF-PACS system, with DICOM support for the tumor segmentation masks. All refactoring must **preserve model outputs, training behavior, and inference logic**.

---

## Repository Structure (concise)
1. /utils.py (Losses, metrics, checkpointing, misc.) (to be removed, see below)
2. /models.py (Model factory + summary + inference loader)
3. /run_training.py (Launcher / hardware-aware presets) (to be absorbed, see below)
4. /train.py (Conductor / end-to-end orchestration)
5. /training.py (Engine / epoch + validation loops)
6. /data_handling.py (Data indexing, transforms, and loaders)
7. /inference.py (Prediction on new scans)

## Strict Rules (Do Not Break)
- **Do not change any algorithmic behavior.**
- **Do not modify default hyperparameters unless explicitly instructed.**
- **Do not rename public functions or classes.**
- **Do not change input/output tensor shapes.**
- **Do not remove comments that document reasoning.**

If unsure → **ask before refactoring.** And refer to code.md. 

## Refactoring Expectations:
When editing code:
- Add PEP 585 type hints to all functions.
- Add Google-style docstrings to every class and function.
- Ensure variable names and flow remain recognizable (no “clever rewrites”).

## Code Style
- Prefer clear, boring code over clever abstractions.
- Max line length: **100**
- Use `typing` types (`dict[str, Any]`, not `Dict` from old style).
- Use snake_case for variables and functions, PascalCase for classes.

### Decoupling Rules
- Move `BraTSMetrics` from `utils.py` to `metrics.py`
- Move logging helpers to `logging_utils.py`
- Remove `utils.py`, but **update all imports accordingly**.
- Single entrypoint train.py.
- Merge all hardware-detection logic from run_training.py into train.py
- Make train.py the only executable entrypoint for starting training.
- train.py should:
Detect and select correct hardware (GPU, BF16 support, etc.).
Load TrainingConfig and apply hardware-dependent settings.
Call data_handling.py to build data loaders.
Call models.py to build the model.
Create optimizer, scheduler, and metrics.
Instantiate Trainer from training.py and call trainer.train().

## Logging and Outputs
- After `trainer.train()`, write training history to CSV:
  `log_dir/training_history.csv`
  Columns: `epoch, train_loss, val_loss, val_dice`

- During inference:
  Save segmentation masks to disk.
  Use config-controlled saving strategy:
  - save_all = True (default) OR
  - save_every_k = <int> OR
  - save_first_n = <int>
  Choose a reasonable default that avoids “explosive” output size but still behaves sensibly for typical runs.
  Ensure no change to the core inference logic or Dice evaluation—only the mask-writing selection is made more controlled.

## Workflow When Asking Claude
**Always do this before writing code:**
1. Generate a **plan** (do not write code yet).
2. Review plan.
3. After approval → apply changes.