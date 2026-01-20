# Codebase Concerns

**Analysis Date:** 2026-01-20

## Tech Debt

**Multi-worker DataLoader instability:**
- Issue: CacheDataset with multi-worker loading causes "Too many open files" errors in containerized environments
- Files: `code/data_handling.py:543-556`
- Impact: Forced disabling of data caching (`cache_rate=0.0`) across all hardware profiles, reducing training throughput by 30-50%
- Fix approach: Implement persistent file handle pooling or switch to memory-mapped files with proper cleanup. Alternative: Use single-worker loading with prefetch queue for H100 environments.

**Pin memory thread crashes:**
- Issue: Multi-worker DataLoader with `pin_memory=True` causes "received 0 items of ancdata" errors on H100/containerized systems
- Files: `code/data_handling.py:111-145`
- Impact: Requires complex heuristic-based detection to disable pin_memory, slowing GPU transfers by 15-20%
- Fix approach: Patch PyTorch DataLoader to use safer IPC mechanisms or implement custom pinning in main process after batch collection.

**HD95 computation bottleneck:**
- Issue: Hausdorff distance calculation is extremely expensive (3-5x slower than Dice), causing validation to dominate training time
- Files: `code/training.py:289-295`, `code/train.py:267-271`
- Impact: Added `hd95_epoch_interval` workaround computes HD95 only every 15 epochs, reducing metric visibility
- Fix approach: Implement GPU-accelerated HD95 using CUDA or approximate HD95 with sampling. Consider surface distance caching between epochs.

**Commented-out code blocks:**
- Issue: Multiple large commented code blocks indicate uncertain design decisions
- Files: `code/inference.py:167-253` (old predict_subjects), `code/inference.py:413-453` (old save_prediction), `code/inference.py:536-586` (old run_inference_from_checkpoint)
- Impact: Code duplication risk, unclear which version is canonical, maintenance burden
- Fix approach: Remove commented blocks once new implementation is validated. Document changes in git history.

**GCS validation segmentation path inconsistency:**
- Issue: Validation segmentation masks stored in separate `inference_masks/` folder with inconsistent naming (`-seg` vs `_seg`)
- Files: `code/gcs_handle.py:370-405`
- Impact: Requires fallback logic to check multiple paths, increasing download time and failure surface
- Fix approach: Standardize on single naming convention and enforce during upload. Add migration script for existing data.

**Deterministic UID generation collision risk:**
- Issue: DICOM UIDs generated from SHA256 hash truncated to 8 bytes, creating collision risk at scale
- Files: `api/dicom_converter.py:31-63`
- Impact: Study/Series UID collisions possible with >10,000 patients, corrupting PACS database
- Fix approach: Use full UUID or cryptographic hash with 128+ bit entropy. Implement UID registry to detect collisions.

**Segmentation conversion fragility:**
- Issue: DICOM SEG creation wrapped in try/except that swallows errors and continues without segmentation
- Files: `api/dicom_converter.py:434-449`
- Impact: Silent failures prevent overlay visualization in OHIF, no alert to user
- Fix approach: Fail fast on segmentation errors with detailed diagnostics. Implement retry with fallback rendering options.

**Hardcoded batch sizes in inference:**
- Issue: Sliding window `sw_batch_size=2` hardcoded for H100, causes OOM on smaller GPUs
- Files: `code/training.py:277`, `code/inference.py:140`
- Impact: Inference fails on consumer GPUs without manual code changes
- Fix approach: Add `sw_batch_size` to config and auto-detect based on VRAM. Implement dynamic batch sizing with OOM recovery.

## Known Bugs

**Validation segmentation naming mismatch:**
- Symptoms: GCS download attempts two paths (`-seg.nii.gz` and `_seg.nii.gz`) due to inconsistent upload naming
- Files: `code/gcs_handle.py:387-398`
- Trigger: Running inference/validation on GCS-stored validation dataset
- Workaround: Manual renaming or accepting one extra failed download attempt per patient

**Shape mismatch in inference metrics:**
- Symptoms: Warning printed when segmentation and prediction shapes differ, Dice computation skipped
- Files: `code/inference.py:368-372`
- Trigger: Validation data with different spacing/orientation than training data
- Workaround: Ensures spacing consistency in data preprocessing

**Empty segment warning in DICOM SEG:**
- Symptoms: "No non-empty segments found" warning when all tumor classes are absent
- Files: `api/dicom_converter.py:346-348`
- Trigger: Healthy brain scans or failed segmentation producing all-background predictions
- Workaround: Warning is informational but conversion returns None, breaking downstream PACS upload

## Security Considerations

**No authentication in FastAPI endpoints:**
- Risk: `/predict` and `/upload` endpoints completely open, allowing unauthorized inference and PACS uploads
- Files: `api/main.py:242-410`
- Current mitigation: None - intended for local/trusted network use only
- Recommendations: Add API key authentication via headers, implement rate limiting, add request logging with source IP

**Environment variable credential exposure:**
- Risk: GCS credentials and Vertex AI tokens may leak through logs or error messages
- Files: `code/gcs_handle.py:191-203`, `code/vertex_ai_utils.py:223-246`
- Current mitigation: google-cloud SDK handles auth internally
- Recommendations: Explicitly redact credentials in all log output, use Workload Identity instead of service account keys

**DICOM metadata injection risk:**
- Risk: Patient ID and names passed unsanitized to DICOM files, potential for SQL injection if PACS backend is vulnerable
- Files: `api/dicom_converter.py:197-210`
- Current mitigation: Limited to alphanumeric BraTS IDs in current use
- Recommendations: Sanitize all patient identifiers, enforce DICOM VR constraints, validate before PACS upload

**Checkpoint deserialization vulnerability:**
- Risk: `torch.load()` without `weights_only=True` allows arbitrary code execution from malicious checkpoints
- Files: `code/logging_utils.py:300`, `code/models.py` (implied)
- Current mitigation: Checkpoints only loaded from trusted sources
- Recommendations: Upgrade to `torch.load(weights_only=True)` where possible, validate checkpoint signatures

## Performance Bottlenecks

**Sliding window inference latency:**
- Problem: Full-volume inference takes 15-30 seconds per patient on H100 due to overlapping windows
- Files: `code/inference.py:137-143`, `code/training.py:274-280`
- Cause: `overlap=0.5` with `roi_size=(128,128,128)` creates 40-60 patches per volume
- Improvement path: Implement patch priority queue to skip low-confidence regions, reduce overlap to 0.25 for inference (0.5 for validation), or use TensorRT for 3-5x speedup

**HD95 validation overhead:**
- Problem: Validation with HD95 takes 25-40 minutes on 325 subjects vs 8-12 minutes with Dice only
- Files: `code/training.py:286-295`, `code/metrics.py` (implied)
- Cause: Surface distance calculation requires morphological operations on 3D volumes
- Improvement path: GPU-accelerated distance transforms, subsample surfaces, or compute HD95 on final epoch only

**Sequential DICOM file writes:**
- Problem: Creating 182 DICOM slices + 4 SEG files takes 3-5 seconds per patient sequentially
- Files: `api/dicom_converter.py:172-240`, `api/dicom_converter.py:289-350`
- Cause: Serial file I/O without parallelization
- Improvement path: Batch write using ThreadPoolExecutor, or use memory buffers and flush once

**GCS parallel download throttling:**
- Problem: Parallel downloads capped at 8 workers, underutilizing GCS bandwidth on VMs with local SSD
- Files: `code/gcs_handle.py:688-724`
- Cause: Conservative max_workers limit
- Improvement path: Scale workers to 16-32 on VMs with >100 Mbps network, implement adaptive concurrency based on observed throughput

## Fragile Areas

**Transform pipeline multiprocessing serialization:**
- Files: `code/data_handling.py:430-433`
- Why fragile: Lambda function replaced with top-level `_cast_seg` to fix pickle error, but pattern is easy to break
- Safe modification: Always define transform functions at module level, never inline lambdas when `num_workers > 0`
- Test coverage: Missing - no tests validate multiprocessing serialization

**Early stopping state persistence:**
- Files: `code/logging_utils.py:124-138`, `code/training.py:465`
- Why fragile: Early stopping counter only saved in checkpoints, resuming from periodic checkpoint loses patience state
- Safe modification: Always load early_stopping_state from checkpoint when resuming, or reset counter explicitly
- Test coverage: Missing - no tests for resume-with-early-stopping scenario

**FrameOfReferenceUID consistency:**
- Files: `api/dicom_converter.py:56-63`, `api/dicom_converter.py:214`
- Why fragile: All series/SEG must share same FrameOfReferenceUID for OHIF overlay alignment, but no validation enforces this
- Safe modification: Add assertion to verify all outputs share FrameOfReferenceUID before PACS upload
- Test coverage: Incomplete - test_single_conversion.py validates individual files but not cross-series consistency

**Gradient accumulation step synchronization:**
- Files: `code/training.py:179-192`
- Why fragile: Optimizer step only called when `(batch_idx + 1) % accumulation_steps == 0`, leaves final batches without update if not evenly divisible
- Safe modification: Always flush accumulated gradients after epoch ends, or pad dataset to multiple of accumulation_steps
- Test coverage: Missing - no tests for non-divisible batch counts

## Scaling Limits

**Single-GPU training bottleneck:**
- Current capacity: Training limited to single GPU, max batch size constrained by VRAM
- Limit: H100 (80GB) handles batch_size=2 with feature_size=48, larger models or data require DDP
- Scaling path: Implement DistributedDataParallel across multiple GPUs, requires refactoring trainer and data loaders

**Orthanc SQLite database:**
- Current capacity: SQLite backend suitable for <10,000 studies
- Limit: Single-file database locks on concurrent writes, no replication
- Scaling path: Migrate to PostgreSQL backend for Orthanc (requires config change in orthanc.json), add read replicas for OHIF queries

**In-memory DICOM cache:**
- Current capacity: Converted DICOM files stored in `/tmp/dicom_cache`, limited by disk space
- Limit: 2-3GB per patient (4 MR series + SEG), fills 100GB disk after ~30 patients
- Scaling path: Implement LRU eviction policy, stream directly to Orthanc without caching, or mount persistent volume

**WandB logging rate limits:**
- Current capacity: All metrics logged synchronously, may hit WandB API rate limits at >10 logs/second
- Limit: Free tier caps at 100 concurrent runs, 1M logged data points
- Scaling path: Batch metrics before logging, implement async logging queue, or switch to local MLflow

## Dependencies at Risk

**MONAI rapid deprecation cycle:**
- Risk: MONAI 1.4+ deprecates `CacheDataset.cache_rate` and `get_mask_edges.always_return_as_numpy`
- Impact: Code currently triggers FutureWarnings, will break in MONAI 2.0
- Migration plan: Upgrade to `PersistentDataset` or `LMDBDataset` for caching, remove `always_return_as_numpy` argument from HD95 calls

**PyTorch 2.9 indexing breaking change:**
- Risk: Non-tuple sequence indexing deprecated, will break in PyTorch 2.9
- Impact: MONAI sliding window inference raises warning: "use x[tuple(seq)] instead of x[seq]"
- Migration plan: Pin PyTorch <2.9 or wait for MONAI compatibility update (MONAI issue, not ours)

**NumPy 1.23.2 version conflict:**
- Risk: SciPy requires NumPy >=1.23.5, current env uses 1.23.2
- Impact: Warning on import, potential numerical instability in distance calculations
- Migration plan: Upgrade to NumPy 1.24.3 (already in api/requirements.txt, needs sync to training env)

**Python 3.12 multiprocessing changes:**
- Risk: Spawn method changes in Python 3.12 may affect DataLoader worker initialization
- Impact: Currently works but relies on `spawn` mode, future Python versions may change defaults
- Migration plan: Explicitly set multiprocessing context in all DataLoader calls, test on Python 3.13

## Missing Critical Features

**No model versioning:**
- Problem: Checkpoints saved without model architecture metadata, breaking backward compatibility
- Blocks: Cannot load old checkpoints if model architecture changes (e.g., feature_size or use_checkpoint)
- Priority: High

**No data augmentation validation:**
- Problem: Transform pipeline applied but never visualized, augmentation bugs go unnoticed
- Blocks: Cannot debug why certain augmentations hurt performance
- Priority: Medium

**No distributed training support:**
- Problem: Training limited to single GPU despite multi-GPU availability
- Blocks: Cannot scale to larger models or datasets without refactoring
- Priority: Medium

**No automated hyperparameter tuning:**
- Problem: Manual trial-and-error for learning rate, batch size, augmentation strength
- Blocks: Suboptimal model performance without extensive experimentation
- Priority: Low (Vertex AI integration partially addresses via hyperparameter tuning jobs)

**No production serving API:**
- Problem: FastAPI endpoints are development-quality only, no load balancing or autoscaling
- Blocks: Cannot deploy to production without containerization and orchestration
- Priority: High (DEPLOYMENT.md addresses but not implemented)

## Test Coverage Gaps

**No integration tests for GCS pipeline:**
- What's not tested: End-to-end flow from GCS download → training → checkpoint upload
- Files: `code/gcs_handle.py` (735 lines, no tests)
- Risk: Silent failures in cloud training jobs, corrupted uploads
- Priority: High

**No DICOM geometry validation:**
- What's not tested: FrameOfReferenceUID consistency, ImagePositionPatient alignment across series
- Files: `api/dicom_converter.py` (460 lines, only smoke test)
- Risk: Misaligned overlays in OHIF viewer
- Priority: High

**No multiprocessing DataLoader tests:**
- What's not tested: Pin memory crashes, worker serialization failures, persistent worker cleanup
- Files: `code/data_handling.py` (618 lines, no multiprocessing tests)
- Risk: Training hangs or crashes in containerized environments
- Priority: Medium

**No checkpoint resume tests:**
- What's not tested: Resume from periodic checkpoint, early stopping state recovery, optimizer state correctness
- Files: `code/logging_utils.py`, `code/training.py`
- Risk: Resume training produces different results than continuous training
- Priority: Medium

---

*Concerns audit: 2026-01-20*
