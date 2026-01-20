"""
Vertex AI Integration Utilities

Provides helpers for:
- Detecting Vertex AI Training environment
- Vertex AI Vizier hyperparameter tuning
- Metrics reporting to Vertex AI

This module enables seamless integration with Google Cloud Vertex AI for:
1. Running training jobs in managed containers
2. Hyperparameter optimization with Vizier
3. Experiment tracking and metrics logging
"""

import os
from typing import Any
import logging

# Try to import Vertex AI SDK, but don't fail if not available
try:
    from google.cloud import aiplatform
    VERTEX_AVAILABLE = True
except ImportError:
    VERTEX_AVAILABLE = False
    logging.debug("google-cloud-aiplatform not installed. Vertex AI features disabled.")


# ========================================================================
# Environment Detection
# ========================================================================


def is_vertex_ai_environment() -> bool:
    """
    Detect if running in Vertex AI Training job.

    Checks for Vertex AI-specific environment variables set by the platform.

    Returns:
        True if running in Vertex AI, False otherwise
    """
    # Vertex AI sets CLOUD_ML_JOB_ID environment variable
    return os.getenv("CLOUD_ML_JOB_ID") is not None


def get_vertex_ai_metadata() -> dict[str, str | None]:
    """
    Extract Vertex AI job metadata from environment variables.

    Returns:
        Dictionary with:
            - job_id: Vertex AI job ID
            - trial_id: Vizier trial ID (if hyperparameter tuning)
            - replica_index: Replica index for distributed training
    """
    return {
        "job_id": os.getenv("CLOUD_ML_JOB_ID"),
        "trial_id": os.getenv("CLOUD_ML_TRIAL_ID"),  # Only set for Vizier trials
        "replica_index": os.getenv("CLOUD_ML_REPLICA_INDEX", "0"),
    }


# ========================================================================
# Metrics Reporting for Vizier
# ========================================================================


def report_metric_to_vizier(
    metric_name: str,
    metric_value: float,
    step: int | None = None,
) -> None:
    """
    Report metric to Vertex AI Vizier for hyperparameter tuning.

    This function reports metrics back to Vizier during hyperparameter
    optimization trials. Vizier uses these metrics to guide the search
    for optimal hyperparameters.

    Args:
        metric_name: Name of the metric (e.g., "val_dice")
        metric_value: Numeric value of the metric
        step: Optional step number (epoch)

    Note:
        Only works when running as part of a Vizier hyperparameter tuning job.
        Silently returns if not in a Vizier trial.
    """
    if not is_vertex_ai_environment():
        return

    trial_id = os.getenv("CLOUD_ML_TRIAL_ID")
    if not trial_id:
        # Not a Vizier trial, just a regular Vertex AI job
        return

    # In Vertex AI Vizier, metrics are reported via stdout in a specific format
    # The platform automatically parses these logs
    # Format: cloudml-hypertune-metric: {"metric": "metric_name", "value": value}

    import json

    metric_dict = {
        "metric": metric_name,
        "value": float(metric_value),
    }

    if step is not None:
        metric_dict["global_step"] = int(step)

    # Special stdout format that Vertex AI parses
    print(f"cloudml-hypertune-metric: {json.dumps(metric_dict)}")
    logging.debug(f"[Vizier] Reported {metric_name}={metric_value} (step={step})")


# ========================================================================
# Vertex AI Callback for Training Integration
# ========================================================================


class VertexAICallback:
    """
    Callback for reporting training metrics to Vertex AI.

    This callback integrates with the training loop to automatically
    report metrics to Vertex AI Vizier for hyperparameter optimization.

    Example usage:
        >>> callback = VertexAICallback(primary_metric="val_dice")
        >>>
        >>> # In training loop:
        >>> for epoch in range(num_epochs):
        >>>     metrics = {"val_dice": 0.85, "val_loss": 0.23}
        >>>     callback.on_epoch_end(epoch, metrics)
    """

    def __init__(
        self,
        primary_metric: str = "val_dice",
        report_all_metrics: bool = False,
    ):
        """
        Initialize Vertex AI callback.

        Args:
            primary_metric: Main metric for Vizier optimization (e.g., "val_dice")
            report_all_metrics: If True, report all metrics; if False, only primary
        """
        self.primary_metric = primary_metric
        self.report_all_metrics = report_all_metrics
        self.is_vertex = is_vertex_ai_environment()
        self.metadata = get_vertex_ai_metadata() if self.is_vertex else {}

        if self.is_vertex:
            logging.info(f"[Vertex AI] Callback initialized")
            logging.info(f"  Job ID: {self.metadata.get('job_id')}")

            if self.metadata.get('trial_id'):
                logging.info(f"  Trial ID: {self.metadata['trial_id']} (Vizier)")
                logging.info(f"  Primary metric: {self.primary_metric}")
            else:
                logging.info("  Running as standard Vertex AI job (not Vizier)")

    def on_epoch_end(self, epoch: int, metrics: dict[str, float]) -> None:
        """
        Called at end of each training epoch to report metrics.

        Args:
            epoch: Current epoch number (0-indexed)
            metrics: Dictionary of metric name -> value
        """
        if not self.is_vertex:
            return

        # Always report primary metric to Vizier
        if self.primary_metric in metrics:
            report_metric_to_vizier(
                metric_name=self.primary_metric,
                metric_value=metrics[self.primary_metric],
                step=epoch,
            )

        # Optionally report all metrics
        if self.report_all_metrics:
            for name, value in metrics.items():
                if name != self.primary_metric:  # Already reported
                    report_metric_to_vizier(
                        metric_name=name,
                        metric_value=value,
                        step=epoch,
                    )

        # Log to stdout for Vertex AI logs
        metric_str = ", ".join(f"{k}={v:.4f}" for k, v in metrics.items())
        print(f"[Vertex AI] Epoch {epoch + 1}: {metric_str}")


# ========================================================================
# Vertex AI Experiment Tracking (Optional Advanced Feature)
# ========================================================================


def initialize_vertex_experiment(
    experiment_name: str,
    project_id: str | None = None,
    location: str = "us-central1",
) -> Any | None:
    """
    Initialize Vertex AI Experiment for tracking runs.

    This is an optional advanced feature for experiment management.
    Not required for basic training or Vizier integration.

    Args:
        experiment_name: Name for the experiment
        project_id: GCP project ID (auto-detected if None)
        location: GCP region

    Returns:
        Experiment object or None if not available
    """
    if not VERTEX_AVAILABLE:
        logging.warning("Vertex AI SDK not available, experiment tracking disabled")
        return None

    try:
        # Initialize Vertex AI
        if project_id is None:
            # Try to auto-detect from environment or metadata
            from gcs_handle import detect_gcp_environment
            gcp_env = detect_gcp_environment()
            project_id = gcp_env.get("project_id")

        if project_id is None:
            logging.warning("Could not determine GCP project ID for Vertex AI")
            return None

        aiplatform.init(project=project_id, location=location)

        # Get or create experiment
        experiment = aiplatform.Experiment(experiment_name)
        logging.info(f"✓ Vertex AI Experiment: {experiment_name}")
        return experiment

    except Exception as e:
        logging.warning(f"Failed to initialize Vertex AI experiment: {e}")
        return None


# ========================================================================
# Utility Functions
# ========================================================================


def get_vertex_tensorboard_uri() -> str | None:
    """
    Get Vertex AI TensorBoard URI if available.

    Returns:
        TensorBoard URI or None
    """
    return os.getenv("AIP_TENSORBOARD_LOG_DIR")


def is_distributed_training() -> bool:
    """
    Check if running distributed training in Vertex AI.

    Returns:
        True if distributed (multiple replicas)
    """
    replica_count = os.getenv("CLUSTER_SPEC")
    return replica_count is not None


# ========================================================================
# Example Usage
# ========================================================================


if __name__ == "__main__":
    """Test Vertex AI utilities"""
    print("Testing Vertex AI utilities...\n")

    # Check environment
    if is_vertex_ai_environment():
        print("✓ Running in Vertex AI")
        metadata = get_vertex_ai_metadata()
        print(f"  Job ID: {metadata['job_id']}")
        print(f"  Trial ID: {metadata.get('trial_id', 'N/A')}")
    else:
        print("✗ Not running in Vertex AI (local environment)")

    # Test callback
    callback = VertexAICallback(primary_metric="val_dice")

    # Simulate training
    print("\nSimulating training epochs:")
    for epoch in range(3):
        metrics = {
            "train_loss": 0.5 - epoch * 0.1,
            "val_loss": 0.4 - epoch * 0.08,
            "val_dice": 0.7 + epoch * 0.05,
        }
        callback.on_epoch_end(epoch, metrics)

    print("\n✓ Test complete")
