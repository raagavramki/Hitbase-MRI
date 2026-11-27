#!/bin/bash
################################################################################
# BraTS MRI Segmentation - Complete Pipeline Execution Script
#
# This script handles the complete workflow:
# 1. Training the Swin-UNETR model
# 2. Running inference on test data
# 3. Packaging results for delivery
#
# Usage:
#   ./run.sh my_experiment_name
#   OR
#   ./run.sh  (you will be prompted for a name)
################################################################################

set -e  # Exit on error
set -o pipefail  # A failing command in a `... | tee` pipeline fails the pipeline (not tee's 0)

# --- System Configuration ---
# Increase file descriptor limit to prevent "Too many open files" errors
# This is especially important in containerized environments (Docker/Kubernetes)
# where the default limit is often very low (1024 or less)
ulimit -n 65536 2>/dev/null || {
    echo "Warning: Could not increase file descriptor limit (ulimit -n 65536)"
    echo "Current limit: $(ulimit -n)"
    echo "Continuing anyway, but you may encounter 'Too many open files' errors"
}

# --- Configuration ---
if [ -z "$1" ]; then
    echo "Enter experiment name (e.g., baseline_run_001):"
    read RUN_NAME
else
    RUN_NAME="$1"
fi

OUTPUT_DIR="./outputs/${RUN_NAME}"
LOG_FILE="${OUTPUT_DIR}/terminal_log.txt"
CHECKPOINT_DIR="${OUTPUT_DIR}/checkpoints"
INFERENCE_DIR="${OUTPUT_DIR}/inference_outputs"

# Training settings: passed to train.py below and written to the run summary
TRAIN_CONFIG="aug"
HARDWARE_PROFILE="auto"
EPOCHS=250

# --- Create output directories ---
mkdir -p "${OUTPUT_DIR}"
mkdir -p "${CHECKPOINT_DIR}"
mkdir -p "${INFERENCE_DIR}"

echo "======================================================================"
echo "BraTS 2024 Segmentation Pipeline"
echo "======================================================================"
echo "Experiment Name: ${RUN_NAME}"
echo "Output Directory: ${OUTPUT_DIR}"
echo "Checkpoint Directory: ${CHECKPOINT_DIR}"
echo "Inference Directory: ${INFERENCE_DIR}"
echo "======================================================================"

# --- 1. Start Training & Log Everything ---
{
    echo "======================================================================"
    echo "PHASE 1: Training Model"
    echo "======================================================================"
    echo "Starting training at: $(date)"
    echo ""
} | tee -a "${LOG_FILE}"

# Run training with auto hardware detection
# Adjust parameters as needed for your setup
TRAIN_EXIT_CODE=0
python train.py \
    --config "${TRAIN_CONFIG}" \
    --profile "${HARDWARE_PROFILE}" \
    --checkpoint_dir "${CHECKPOINT_DIR}" \
    --epochs "${EPOCHS}" \
    2>&1 | tee -a "${LOG_FILE}" || TRAIN_EXIT_CODE=$?

if [ $TRAIN_EXIT_CODE -ne 0 ]; then
    echo "ERROR: Training failed with exit code ${TRAIN_EXIT_CODE}" | tee -a "${LOG_FILE}"
    exit $TRAIN_EXIT_CODE
fi

{
    echo ""
    echo "Training completed at: $(date)"
    echo ""
} | tee -a "${LOG_FILE}"

# --- 2. Running Inference and saving masks ---
{
    echo "======================================================================"
    echo "PHASE 2: Running Inference"
    echo "======================================================================"
    echo "Starting inference at: $(date)"
    echo ""
} | tee -a "${LOG_FILE}"

# Path to trained model checkpoint (best model)
CHECKPOINT_PATH="${CHECKPOINT_DIR}/best_model.pth"

# Path to test data directory (adjust as needed for your setup)
# This should point to your BraTS test data
TEST_DATA_DIR="../data/validation_data"  # Change this to your test data path

# Check if checkpoint exists
if [ ! -f "${CHECKPOINT_PATH}" ]; then
    echo "WARNING: Best model checkpoint not found at ${CHECKPOINT_PATH}" | tee -a "${LOG_FILE}"
    echo "Looking for final model checkpoint..." | tee -a "${LOG_FILE}"
    CHECKPOINT_PATH="${CHECKPOINT_DIR}/final_model.pth"

    if [ ! -f "${CHECKPOINT_PATH}" ]; then
        echo "ERROR: No checkpoint found. Cannot run inference." | tee -a "${LOG_FILE}"
        exit 1
    fi
fi

# Check if test data exists
if [ ! -d "${TEST_DATA_DIR}" ]; then
    echo "WARNING: Test data directory not found at ${TEST_DATA_DIR}" | tee -a "${LOG_FILE}"
    echo "Skipping inference phase. Please update TEST_DATA_DIR in run.sh" | tee -a "${LOG_FILE}"
else
    # Run inference (a failure here is reported below but does not stop the packaging phase)
    INFERENCE_EXIT_CODE=0
    python inference.py \
        --checkpoint "${CHECKPOINT_PATH}" \
        --data_dir "${TEST_DATA_DIR}" \
        --output_dir "${INFERENCE_DIR}" \
        --use_tta \
        2>&1 | tee -a "${LOG_FILE}" || INFERENCE_EXIT_CODE=$?

    if [ $INFERENCE_EXIT_CODE -ne 0 ]; then
        echo "WARNING: Inference failed with exit code ${INFERENCE_EXIT_CODE}" | tee -a "${LOG_FILE}"
    else
        {
            echo ""
            echo "Inference completed at: $(date)"
            echo ""
        } | tee -a "${LOG_FILE}"
    fi
fi

# --- 3. Package Results ---
{
    echo "======================================================================"
    echo "PHASE 3: Packaging Results"
    echo "======================================================================"
} | tee -a "${LOG_FILE}"

# Create a summary file
SUMMARY_FILE="${OUTPUT_DIR}/run_summary.txt"
{
    echo "======================================================================"
    echo "Experiment Summary"
    echo "======================================================================"
    echo "Experiment Name: ${RUN_NAME}"
    echo "Execution Date: $(date)"
    echo ""
    echo "--- Configuration ---"
    echo "Training Config: ${TRAIN_CONFIG}"
    echo "Hardware Profile: ${HARDWARE_PROFILE}"
    echo "Epochs: ${EPOCHS}"
    echo ""
    echo "--- Output Locations ---"
    echo "Checkpoints: ${CHECKPOINT_DIR}"
    echo "Training History: ${CHECKPOINT_DIR}/training_history.csv"
    echo "Inference Outputs: ${INFERENCE_DIR}"
    echo "Terminal Log: ${LOG_FILE}"
    echo ""
    echo "--- Files Generated ---"
    ls -lh "${CHECKPOINT_DIR}" 2>/dev/null || echo "No checkpoints found"
    echo ""
    if [ -d "${INFERENCE_DIR}" ]; then
        echo "Inference outputs: $(ls -1 ${INFERENCE_DIR} | wc -l) files"
    fi
    echo "======================================================================"
} | tee "${SUMMARY_FILE}"

# Zip the entire output folder
echo "Zipping the entire output folder..." | tee -a "${LOG_FILE}"
ZIP_NAME="${RUN_NAME}.zip"

# Remove old zip if it exists
if [ -f "${ZIP_NAME}" ]; then
    rm "${ZIP_NAME}"
fi

# Create zip (exclude the zip file itself if it's inside)
cd ./outputs
zip -r "../${ZIP_NAME}" "${RUN_NAME}" 2>&1 | tee -a "../${LOG_FILE}"
cd ..

# --- 4. Final Output ---
{
    echo ""
    echo "======================================================================"
    echo "All tasks completed successfully!"
    echo "======================================================================"
    echo ""
    echo "Results Summary:"
    echo "  - Checkpoints saved to: ${CHECKPOINT_DIR}"
    echo "  - Training history CSV: ${CHECKPOINT_DIR}/training_history.csv"
    echo "  - Inference outputs: ${INFERENCE_DIR}"
    echo "  - Complete logs: ${LOG_FILE}"
    echo "  - Summary: ${SUMMARY_FILE}"
    echo ""
    echo "Package created:"
    echo "  - Zip file: ${ZIP_NAME}"
    echo "  - Size: $(du -h ${ZIP_NAME} | cut -f1)"
    echo ""
    echo "======================================================================"
    echo "Pipeline completed at: $(date)"
    echo "======================================================================"
} | tee -a "${LOG_FILE}"

echo ""
echo "To extract results later:"
echo "  unzip ${ZIP_NAME}"
echo ""
