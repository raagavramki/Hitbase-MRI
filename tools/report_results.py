"""Build the results report from artefacts that already exist. CPU only; no model is loaded.

Reads:
    code/checkpoints/{base_run2,data_aug3}/training_history.csv
    code/outputs/log_baserun1.txt
    code/outputs/base_run2/terminal_log.txt (stands in for base_run2's training_history.csv,
        which is not tracked in git, when that file is absent)
    code/outputs/data_aug3/terminal_log.txt (HD95)
    data/training_data1_v2, data/training_data_additional (file names only, for the split audit;
        optional: without the BraTS data the audit is skipped and its committed results are kept)

Writes:
    docs/img/val_dice_{light,dark}.png
    docs/img/loss_curves_{light,dark}.png
    docs/results/runs_summary.csv
    docs/results/split_audit.csv
    docs/results/RESULTS.md

Usage (from the repo root):
    python tools/report_results.py
"""

from __future__ import annotations

import glob
import os
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.model_selection import train_test_split  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG_DIR = os.path.join(REPO, "docs", "img")
RES_DIR = os.path.join(REPO, "docs", "results")

# Mirrors TrainingConfig in code/train.py (data_roots, val_split=0.2, random_seed=42).
DATA_ROOTS = ["data/training_data1_v2", "data/training_data_additional"]
VAL_SPLIT = 0.2
RANDOM_SEED = 42

RUNS = [
    # key, label, source
    ("base_run1", "Base run 1", "code/outputs/log_baserun1.txt"),
    ("base_run2", "Base run 2", "code/checkpoints/base_run2/training_history.csv"),
    ("data_aug3", "Augmented (data_aug3)", "code/checkpoints/data_aug3/training_history.csv"),
]

# code/checkpoints/ is git-ignored and only data_aug3's training_history.csv is tracked. The
# terminal log of base_run2 is tracked and prints the same per-epoch values to 4 decimal places,
# so it is read instead when the CSV is missing (e.g. on a fresh clone).
LOG_FALLBACK = {
    "code/checkpoints/base_run2/training_history.csv": "code/outputs/base_run2/terminal_log.txt",
}

# Categorical slots 1-3 of the dataviz reference palette, validated for each surface.
THEMES = {
    "light": {
        "surface": "#ffffff", "text": "#191919", "muted": "#666666", "grid": "#e6e6e6",
        "series": ["#257de0", "#f47230", "#00b894"],
    },
    "dark": {
        "surface": "#0d1117", "text": "#efefef", "muted": "#9c9c9c", "grid": "#30363d",
        "series": ["#338ced", "#e76624", "#00a888"],
    },
}


def resolve_source(source: str) -> str:
    """Return `source`, or its tracked log fallback when `source` does not exist."""
    if os.path.exists(os.path.join(REPO, source)) or source not in LOG_FALLBACK:
        return source
    return LOG_FALLBACK[source]


def load_run(source: str, with_losses: bool = False) -> pd.DataFrame:
    """Load per-epoch metrics for one run as a DataFrame with an `epoch` column.

    Args:
        source: Path relative to the repo root: a training_history.csv or a terminal log.
        with_losses: For a log, also read the `Train Loss` / `Val Loss` lines, giving the same
            columns as training_history.csv. Used when a log stands in for a missing CSV.

    Returns:
        One row per epoch with `epoch`, `val_dice` and, when available, `train_loss`, `val_loss`.
    """
    path = os.path.join(REPO, source)
    if path.endswith(".csv"):
        # val_hausdorff is misaligned in the CSV (see load_hd95); HD95 is read from the log.
        return pd.read_csv(path).drop(columns=["val_hausdorff"], errors="ignore")
    rows: list[dict[str, float]] = []
    epoch = None
    losses: dict[str, float] = {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = re.match(r"Epoch (\d+)/", line.strip())
            if m:
                epoch = int(m.group(1))
                losses = {}
            m = re.search(r"(Train|Val) Loss: ([0-9.]+)", line)
            if m and with_losses:
                losses[f"{m.group(1).lower()}_loss"] = float(m.group(2))
            m = re.search(r"Val Dice: ([0-9.]+)", line)
            if m and epoch is not None:
                rows.append({"epoch": epoch, **losses, "val_dice": float(m.group(1))})
    return pd.DataFrame(rows)


def load_hd95(log_path: str) -> pd.DataFrame:
    """Read `Val HD95` lines from a terminal log, keyed to the epoch they were logged under.

    training_history.csv cannot be used for this: the Trainer appends HD95 only every
    `hd95_epoch_interval` epochs, so the CSV writes those values into rows 1..N instead of
    their real epochs.
    """
    rows: list[dict[str, float]] = []
    epoch = None
    with open(os.path.join(REPO, log_path), encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = re.match(r"Epoch (\d+)/", line.strip())
            if m:
                epoch = int(m.group(1))
            m = re.search(r"Val HD95: ([0-9.]+)", line)
            if m and epoch is not None:
                rows.append({"epoch": epoch, "val_hd95": float(m.group(1))})
    return pd.DataFrame(rows, columns=["epoch", "val_hd95"])


def summarise(runs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per run: epochs completed, best validation Dice and the epoch it occurred."""
    out = []
    for key, label, source in RUNS:
        source = resolve_source(source)  # the file that was actually read
        df = runs[key]
        best = df.loc[df["val_dice"].idxmax()]
        out.append({
            "run": key,
            "label": label,
            "epochs_completed": int(df["epoch"].max()),
            "best_val_dice": round(float(best["val_dice"]), 4),
            "best_epoch": int(best["epoch"]),
            "final_val_dice": round(float(df["val_dice"].iloc[-1]), 4),
            "source": source,
        })
    return pd.DataFrame(out)


def style_axes(ax: plt.Axes, t: dict) -> None:
    """Recessive grid and axes in the theme's muted inks."""
    ax.set_facecolor(t["surface"])
    ax.grid(axis="y", color=t["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(t["grid"])
    ax.tick_params(colors=t["muted"], labelsize=9)
    ax.xaxis.label.set_color(t["muted"])
    ax.yaxis.label.set_color(t["muted"])


def plot_val_dice(runs: dict[str, pd.DataFrame], summary: pd.DataFrame, mode: str) -> str:
    """Validation Dice per epoch for all runs, direct-labelled at each run's best epoch."""
    t = THEMES[mode]
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=160, facecolor=t["surface"])
    style_axes(ax, t)
    # Label offsets (points) chosen so direct labels clear the neighbouring lines.
    offsets = {"base_run1": (10, -22), "base_run2": (-60, 10), "data_aug3": (-80, 12)}
    for (key, label, _), color in zip(RUNS, t["series"]):
        df = runs[key]
        ax.plot(df["epoch"], df["val_dice"], color=color, linewidth=2, label=label)
        row = summary.set_index("run").loc[key]
        ax.scatter([row.best_epoch], [row.best_val_dice], s=40, color=color,
                   edgecolor=t["surface"], linewidth=2, zorder=3)
        ax.annotate(f"{label}: {row.best_val_dice:.3f} (ep {row.best_epoch})",
                    (row.best_epoch, row.best_val_dice), textcoords="offset points",
                    xytext=offsets[key], fontsize=9, color=t["text"])
    ax.set_xlabel("Epoch")
    ax.set_ylabel("Validation Dice (mean of 4 labels)")
    ax.set_ylim(0, 1)
    fig.suptitle("SwinUNETR on BraTS 2024 GLI: validation Dice per epoch", x=0.06, ha="left",
                 color=t["text"], fontsize=12)
    leg = ax.legend(loc="lower right", frameon=False, fontsize=9)
    for txt in leg.get_texts():
        txt.set_color(t["text"])
    fig.tight_layout()
    path = os.path.join(IMG_DIR, f"val_dice_{mode}.png")
    fig.savefig(path, facecolor=t["surface"])
    plt.close(fig)
    return path


def plot_losses(runs: dict[str, pd.DataFrame], mode: str) -> str:
    """Small multiples: train (solid) vs validation (dashed) loss for runs that logged both."""
    t = THEMES[mode]
    keys = [(k, lbl, c) for (k, lbl, _), c in zip(RUNS, t["series"]) if "train_loss" in runs[k]]
    fig, axes = plt.subplots(1, len(keys), figsize=(8, 3.4), dpi=160, sharey=True,
                             facecolor=t["surface"])
    for ax, (key, label, color) in zip(axes, keys):
        style_axes(ax, t)
        df = runs[key]
        ax.plot(df["epoch"], df["train_loss"], color=color, linewidth=2, label="train")
        ax.plot(df["epoch"], df["val_loss"], color=color, linewidth=2, linestyle="--",
                label="validation")
        ax.set_title(label, color=t["text"], fontsize=10, loc="left")
        ax.set_xlabel("Epoch")
        leg = ax.legend(frameon=False, fontsize=8)
        for txt in leg.get_texts():
            txt.set_color(t["text"])
    axes[0].set_ylabel("Dice + CE loss")
    fig.tight_layout()
    path = os.path.join(IMG_DIR, f"loss_curves_{mode}.png")
    fig.savefig(path, facecolor=t["surface"])
    plt.close(fig)
    return path


def split_audit() -> tuple[pd.DataFrame, dict[str, int]]:
    """Re-create the training split (code/data_handling.py::prepare_brats_data, no metadata)
    from file names and count validation scans whose patient also has a scan in training.

    BraTS 2024 IDs are BraTS-GLI-<patient>-<timepoint>; the patient key drops the timepoint.
    """
    dfs = []
    for root in DATA_ROOTS:
        rows = []
        for t1n in sorted(glob.glob(os.path.join(REPO, root, "*", "*-t1n.nii.gz"))):
            prefix = t1n[: -len("-t1n.nii.gz")]
            mods = [prefix + f"-{m}.nii.gz" for m in ("t1n", "t1c", "t2w", "t2f")]
            if all(os.path.exists(p) for p in mods) and os.path.exists(prefix + "-seg.nii.gz"):
                rows.append({"subject_id": os.path.basename(prefix)})
        dfs.append(pd.DataFrame(rows))
    all_df = pd.concat(dfs, ignore_index=True)
    train_df, val_df = train_test_split(all_df, test_size=VAL_SPLIT, random_state=RANDOM_SEED)

    patient = lambda s: s.rsplit("-", 1)[0]  # noqa: E731
    train_patients = set(train_df["subject_id"].map(patient))
    val_df = val_df.copy()
    val_df["patient"] = val_df["subject_id"].map(patient)
    val_df["patient_in_train"] = val_df["patient"].isin(train_patients)
    stats = {
        "indexed": len(all_df),
        "train": len(train_df),
        "val": len(val_df),
        "val_overlap": int(val_df["patient_in_train"].sum()),
        "val_clean": int((~val_df["patient_in_train"]).sum()),
        "patients_total": all_df["subject_id"].map(patient).nunique(),
    }
    return val_df.sort_values("subject_id"), stats


def missing_data_roots() -> list[str]:
    """Data roots the split audit needs that are absent or hold no scans."""
    return [root for root in DATA_ROOTS
            if not glob.glob(os.path.join(REPO, root, "*", "*-t1n.nii.gz"))]


def committed_split_section() -> list[str]:
    """Return the body of the `## Split audit` section of the existing RESULTS.md.

    A run without the BraTS data rewrites the report; carrying this section over keeps the audit
    that was made with the data instead of dropping it.
    """
    path = os.path.join(RES_DIR, "RESULTS.md")
    body: list[str] = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            text = fh.read().split("\n## Split audit\n", 1)
        if len(text) == 2:
            body = text[1].split("\n## ", 1)[0].strip("\n").split("\n")
    return body or ["Not regenerated: the BraTS data is not present under `data/`."]


def main() -> None:
    os.makedirs(IMG_DIR, exist_ok=True)
    os.makedirs(RES_DIR, exist_ok=True)

    runs = {}
    for key, _, src in RUNS:
        used = resolve_source(src)
        if used != src:
            print(f"{key}: {src} not found; reading the same per-epoch values from {used}")
        runs[key] = load_run(used, with_losses=used != src)
    summary = summarise(runs)
    summary.to_csv(os.path.join(RES_DIR, "runs_summary.csv"), index=False)
    for mode in THEMES:
        plot_val_dice(runs, summary, mode)
        plot_losses(runs, mode)

    missing = missing_data_roots()
    if missing:
        s = (f"Split audit skipped: no BraTS scans under {', '.join(missing)}. Kept the committed "
             "docs/results/split_audit.csv and the 'Split audit' section of RESULTS.md.")
        split_lines = committed_split_section()
    else:
        audit, s = split_audit()
        audit.to_csv(os.path.join(RES_DIR, "split_audit.csv"), index=False)
        split_lines = [
            f"- Indexed labelled scans: {s['indexed']} from {s['patients_total']} patients",
            f"- Split (random per scan, seed {RANDOM_SEED}): {s['train']} train / {s['val']} val",
            f"- Validation scans whose patient also has a scan in training: "
            f"**{s['val_overlap']} of {s['val']}**",
            f"- Validation scans from patients unseen in training: {s['val_clean']}",
            "",
            "The split is random per scan, so follow-up scans of one patient fall on both sides",
            "and the validation Dice above is optimistic for patients the model has not seen.",
            "No labelled test set was held out: the official BraTS 2024 validation set has no",
            "public labels and was used for inference only.",
            "",
            "Per-scan list: `split_audit.csv`.",
        ]

    lines = [
        "# Results",
        "",
        "Generated by `tools/report_results.py` from the 2025 training logs kept in this",
        "repository (`code/outputs/`, `code/checkpoints/data_aug3/training_history.csv`). No model",
        "was re-run; every number below was recorded during training in November 2025. The source",
        "file of each row is listed in `runs_summary.csv`.",
        "",
        "Research prototype: these results are not validated for clinical decision-making.",
        "",
        "| Run | Epochs completed | Best val Dice | Best epoch | Final val Dice |",
        "|---|---|---|---|---|",
    ]
    for r in summary.itertuples():
        lines.append(f"| {r.label} | {r.epochs_completed} | {r.best_val_dice:.4f} | "
                     f"{r.best_epoch} | {r.final_val_dice:.4f} |")
    hd95 = load_hd95("code/outputs/data_aug3/terminal_log.txt")
    hd95.to_csv(os.path.join(RES_DIR, "data_aug3_hd95.csv"), index=False)
    lines += [
        "",
        "Each configuration was run once, so there is no estimate of run-to-run variance. Base",
        "run 1 is a log fragment of six epochs; the rest of that run was not kept.",
        "",
        "## How validation Dice was computed",
        "",
        "- Metric: MONAI `DiceMetric(include_background=False)` with its default",
        "  `ignore_empty=True`, on argmax predictions converted to one-hot (`code/metrics.py`).",
        "- Input: one random crop per validation scan (`RandSpatialCropd` in `mode=\"val\"`,",
        "  `code/data_handling.py`), 96^3 voxels in base_run2 and 128^3 in data_aug3. The crop",
        "  goes through MONAI sliding-window inference with a 128^3 window, which for a crop of",
        "  that size or smaller is a single forward pass. The whole volume is never scored.",
        "- Averaging: per scan, Dice is averaged over those of the four labels (NETC, SNFH, ET,",
        "  RC) that occur in the reference mask of the crop. A label that is absent from the",
        "  reference crop is left out, so predicting it there is not penalised; a crop without",
        "  any labelled voxel is left out altogether. The per-scan values are then averaged over",
        "  the validation scans.",
        "- This is not the BraTS region-wise score (WT / TC / ET) and not the lesion-wise score,",
        "  so it cannot be compared with challenge results.",
        "- The crops are drawn at random at every epoch, so the curve has sampling noise from",
        "  epoch to epoch and the best value is the maximum of a noisy series.",
        "- base_run2 and data_aug3 differ in augmentation, training ROI and validation crop size",
        "  (see `docs/HISTORY.md`), so the two rows are not a controlled comparison.",
        "",
        "## HD95 (data_aug3 only)",
        "",
        "MONAI `HausdorffDistanceMetric(percentile=95, include_background=False)`, computed every",
        "15 epochs on the crops of the first 8 validation scans, in voxels of the 1 mm grid. The",
        "metric object is not reset between scans, so each call returns the mean over the scans",
        "seen so far, and the logged value is the mean of those eight running means. The first",
        "scan therefore carries about a third of the weight and the eighth about 2%. Treat the",
        "values as a rough trend indicator, not as a mean over scans.",
        "",
        "Read from the terminal log; the `val_hausdorff` column of `training_history.csv` holds",
        "the same six values in rows 1 to 6 instead of the epochs they belong to.",
        "",
        "| Epoch | HD95 (mm) |",
        "|---|---|",
    ]
    lines += [f"| {int(r.epoch)} | {r.val_hd95:.2f} |" for r in hd95.itertuples()]
    lines += ["", "## Split audit", "", *split_lines]
    with open(os.path.join(RES_DIR, "RESULTS.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")

    print(summary.to_string(index=False))
    print(s)


if __name__ == "__main__":
    main()
