# Coding Conventions

**Analysis Date:** 2026-01-20

## Naming Patterns

**Files:**
- Python modules: snake_case (e.g., `data_handling.py`, `logging_utils.py`, `vertex_ai_utils.py`)
- Test files: Prefix `test_` (e.g., `test_gcs_integration.py`, `test_setup.py`)
- Shell scripts: snake_case with `.sh` extension (e.g., `deploy_to_gcp.sh`)

**Functions:**
- snake_case for all functions (e.g., `create_model()`, `prepare_brats_data()`, `get_base_transforms()`)
- Private/internal functions: Prefix with `_` (e.g., `_build_subject_row()`, `_load_state_dict_flex()`, `_cast_seg()`)
- Factory functions: Prefix with `create_` or `get_` (e.g., `create_optimizer()`, `get_model_for_inference()`)

**Variables:**
- snake_case for all variables (e.g., `train_loader`, `val_dice`, `checkpoint_path`)
- Constants: SCREAMING_SNAKE_CASE (e.g., `WANDB_AVAILABLE`, `API_DIR`, `PROJECT_ROOT`, `CONFIG`)
- Configuration dictionaries: lowercase names (e.g., `config`, `hardware`, `metrics`)

**Classes:**
- PascalCase for all classes (e.g., `TrainingConfig`, `Trainer`, `MetricsCalculator`, `EarlyStopping`, `BraTSInference`)

**Types:**
- Modern PEP 585 type hints used throughout:
  - `dict[str, Any]` instead of `Dict[str, Any]`
  - `list[dict]` instead of `List[dict]`
  - `tuple[int, int, int]` instead of `Tuple[int, int, int]`
  - `Optional[str]` from typing module for nullable values

## Code Style

**Formatting:**
- Max line length: 100 characters (enforced by project rules in `CLAUDE.md`)
- Indentation: 4 spaces (standard Python)
- No automatic formatter detected (no `.prettierrc`, `.black`, etc.)

**Linting:**
- No linting configuration files detected (no `.pylintrc`, `.flake8`, `pyproject.toml` with tool configs)
- Code follows PEP 8 style guide manually

**Docstrings:**
- Google-style docstrings used consistently across all modules
- Every module has a module-level docstring explaining purpose
- All classes and public functions have docstrings
- Docstring structure:
  ```python
  """
  Brief one-line summary.

  Detailed explanation of functionality, often including:
  - Background context
  - Why certain choices were made
  - How it fits into the larger system

  Args:
      param_name: Description of parameter
      another_param: Description with type info

  Returns:
      Description of return value
  """
  ```
- Private functions (`_func`) also have docstrings explaining internal behavior

## Import Organization

**Order:**
1. Standard library imports (e.g., `os`, `time`, `csv`, `pathlib`)
2. Third-party framework imports (e.g., `torch`, `numpy`, `pandas`)
3. MONAI-specific imports
4. Local/relative imports (e.g., `from data_handling import ...`)

**Example from `code/training.py`:**
```python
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

from metrics import MetricsCalculator
from logging_utils import (
    EarlyStopping,
    save_checkpoint,
    load_checkpoint,
    get_lr,
    format_time,
)
```

**Path Aliases:**
- No import path aliases detected (no `@/` or similar)
- Relative imports used for local modules (e.g., `from models import create_model`)

## Error Handling

**Patterns:**
- Try-except blocks with specific exception types where possible
- Informative error messages with context
- Graceful degradation for optional features (e.g., WandB, GCS uploads)
- Example pattern from `code/data_handling.py`:
  ```python
  try:
      meta = pd.read_csv(metadata_path)
      # ... processing ...
      print(f"[data_handling] Merged metadata from {metadata_path}")
  except Exception as e:
      print(f"[data_handling] Failed to merge metadata: {e}")
  ```

**Early returns:**
- Used to handle edge cases early (e.g., `if row is None: continue`)
- Reduces nesting depth

**Assertions:**
- Used for internal consistency checks (e.g., `assert mode in {"train", "val", "infer"}`)
- Used in testing contexts (e.g., `assert hasattr(config, 'use_gcs')`)

## Logging

**Framework:** Print statements (no logging framework like `logging` module)

**Patterns:**
- Module-scoped prefixes in square brackets: `[data_handling]`, `[EarlyStopping]`
- Status indicators: `✓` for success, `✗` for failure, `⚠` for warnings, `ℹ` for info
- Progress bars: `tqdm` library used extensively for loops
- Separators: `"=" * 60` for visual section breaks
- Example:
  ```python
  print(f"[data_handling] Indexed {len(df)} subjects from {data_root}")
  print("✓ Model loaded successfully")
  print(f"⚠ Failed to upload training history to GCS: {e}")
  ```

**WandB Integration:**
- Optional experiment tracking via Weights & Biases
- Controlled by `config.use_wandb` flag
- Metrics logged with namespaces: `train/`, `val/`
- Example: `self.wandb_run.log({f"train/{k}": v for k, v in metrics.items()}, step=epoch)`

## Comments

**When to Comment:**
- Algorithm explanations (e.g., why gradient accumulation, why sliding window)
- Non-obvious choices (e.g., why pin_memory disabled in containers)
- Critical warnings (e.g., "CRITICAL FIX for H100/containerized environments")
- Section dividers:
  ```python
  # ==================== Configuration ====================
  # ==================== Hardware Detection ====================
  ```

**Inline Comments:**
- Used to explain single lines with non-obvious behavior
- Example: `use_checkpoint=False,  # not needed for inference`

**Block Comments:**
- Multi-line explanations before complex sections
- Example from `code/training.py`:
  ```python
  # This implements the standard training loop with several optimizations:
  # - Mixed precision training for faster computation
  # - Gradient accumulation for effective large batch training
  # - Gradient clipping to prevent instability
  # - Progress bar for monitoring
  ```

**Documentation Comments:**
- Background information in docstrings
- Example: "BraTS uses Dice Score and Hausdorff Distance (95th percentile) for evaluation."

**JSDoc/TSDoc:**
- Not applicable (Python codebase)

## Function Design

**Size:**
- Functions range from 10-150 lines
- Long functions are typically training/validation loops with clear section comments
- Helper functions extracted for reusability (e.g., `_build_subject_row()`, `_get_safe_dataloader_config()`)

**Parameters:**
- Use type hints for all parameters
- Optional parameters use `Optional[T]` or default values
- Configuration passed as objects (`TrainingConfig`) rather than many individual params
- Example:
  ```python
  def create_model(
      model_name: str,
      in_channels: int,
      out_channels: int,
      img_size: tuple[int, int, int] = (128, 128, 128),
      feature_size: int = 48,
      use_checkpoint: bool = False,
  ) -> nn.Module:
  ```

**Return Values:**
- Single return type per function (no Union types observed)
- Return type always annotated
- Dictionaries used for returning multiple related values (e.g., `dict[str, float]` for metrics)
- Tuples used for fixed pairs (e.g., `tuple[pd.DataFrame, pd.DataFrame]` for train/val split)

## Module Design

**Exports:**
- All public functions/classes at module level
- Private helpers prefixed with `_`
- No explicit `__all__` declarations
- Example modules:
  - `code/models.py`: Exports `create_model()`, `print_model_summary()`, `get_model_for_inference()`
  - `code/metrics.py`: Exports `MetricsCalculator` class, `post_process_predictions()` function

**Barrel Files:**
- Not used (Python doesn't have this concept)
- Direct imports from modules (e.g., `from models import create_model`)

**Module Structure:**
- Module docstring at top
- Imports
- Constants (if any)
- Helper functions (private, prefixed with `_`)
- Main classes/functions
- Optional `if __name__ == "__main__"` block for testing/examples

**Separation of Concerns:**
- Clean separation: `models.py` (model factory), `losses.py` (loss functions), `metrics.py` (evaluation)
- Training orchestration in `train.py`, training engine in `training.py`
- Data handling isolated in `data_handling.py`

---

*Convention analysis: 2026-01-20*
