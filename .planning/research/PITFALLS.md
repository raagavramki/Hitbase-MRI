# Domain Pitfalls: Custom WebGL Medical Imaging Viewer

**Domain:** Medical imaging viewer (WebGL, 2D/3D MRI, segmentation overlays)
**Researched:** 2026-01-20
**Confidence:** MEDIUM (based on domain expertise, codebase analysis, training knowledge)

**Note:** WebSearch unavailable during research. Findings based on codebase analysis and training knowledge. HIGH confidence items verified against existing codebase issues.

---

## Critical Pitfalls

Mistakes that cause rewrites or major issues. Address in early phases.

### Pitfall 1: NIfTI/DICOM Coordinate System Confusion (RAS vs LPS)

**What goes wrong:** Images appear flipped, mirrored, or rotated. Segmentation overlays do not align with underlying images. Left-right confusion creates clinical risk.

**Why it happens:**
- NIfTI uses RAS+ convention (Right, Anterior, Superior = positive directions)
- DICOM uses LPS+ convention (Left, Posterior, Superior = positive directions)
- Forgetting to apply the conversion results in X and Y axis flips
- Copy-pasting code from tutorials without understanding coordinate systems

**Consequences:**
- Tumors appear on wrong side of brain (CRITICAL clinical error)
- Segmentation mask offset by entire volume width/height
- Users report "overlays don't match" bugs that are difficult to debug

**Prevention:**
1. Establish coordinate convention EARLY and document it explicitly
2. Create a single `CoordinateTransformer` utility class that ALL code paths use
3. Never hand-write coordinate conversions inline - always use the utility
4. Add visual regression tests with known-correct reference images
5. Test with asymmetric phantoms (images that look different when flipped)

**Detection (warning signs):**
- Segmentation appears to "wrap around" or "mirror" the image
- Left/right markers in test images appear reversed
- Overlay is correct in Z but wrong in X or Y

**Phase to address:** Phase 1 (Core rendering) - build into foundation from day one

**Confidence:** HIGH - verified from existing codebase. See `api/dicom_converter.py:119-149` where affine-to-DICOM conversion is already a documented concern.

---

### Pitfall 2: ImagePositionPatient and ImageOrientationPatient Misinterpretation

**What goes wrong:** Slices render in wrong order, appear at wrong positions, or oblique slices display incorrectly.

**Why it happens:**
- `ImagePositionPatient` is the position of the TOP-LEFT corner of the FIRST pixel
- `ImageOrientationPatient` contains direction cosines, not Euler angles
- Developers incorrectly calculate slice positions using wrong formula
- Sorting slices by InstanceNumber instead of calculating from position

**Consequences:**
- Scrolling through slices appears jumpy or non-sequential
- Multi-planar reconstruction shows gaps or overlaps
- Crosshairs in linked views point to wrong location

**Prevention:**
1. Calculate slice position as: `Position = IPP + (row_index * RowSpacing * RowCosines) + (col_index * ColSpacing * ColCosines)`
2. Sort slices by projection onto the slice normal vector, NOT by InstanceNumber
3. Store the slice normal vector (cross product of IOP row and column cosines)
4. Validate: distance between consecutive slices should equal SliceThickness

**Detection (warning signs):**
- Slices appear out of order when scrolling
- "Gap" visible between certain slices in 3D reconstruction
- Position reported in viewer does not match known anatomy

**Phase to address:** Phase 1 (Core rendering) - geometry calculations are foundational

**Confidence:** HIGH - verified from existing codebase issue. See `.planning/codebase/CONCERNS.md:141-145` documenting `FrameOfReferenceUID consistency` as fragile area.

---

### Pitfall 3: Browser Memory Exhaustion with Large Volumes

**What goes wrong:** Browser tab crashes, "Out of Memory" errors, or viewer becomes unresponsive when loading full MRI volumes.

**Why it happens:**
- BraTS volumes are ~240x240x155 voxels x 4 modalities = ~57 million voxels
- At 16-bit precision = ~114 MB per modality, ~456 MB for all 4
- JavaScript Float32Array copies double memory during conversion
- WebGL textures require additional GPU memory allocation
- No garbage collection happens while rendering loop is active

**Consequences:**
- Chrome kills tab after ~2GB memory usage
- Mobile browsers fail with much smaller limits (~500MB)
- Viewer works in development but fails with larger clinical datasets

**Prevention:**
1. Implement lazy loading: only load visible slices + buffer
2. Use TypedArrays directly, avoid intermediate Array conversions
3. Implement memory pooling for texture data
4. Add explicit cleanup in `useEffect` return functions
5. Monitor `performance.memory` (Chrome) and warn user proactively
6. Consider streaming chunks from backend rather than loading entire volume

**Detection (warning signs):**
- Memory usage in DevTools exceeds 500MB per volume
- Loading gets slower as user opens more studies
- Browser becomes sluggish after viewing several patients

**Phase to address:** Phase 2 (after basic rendering works) - optimization phase

**Confidence:** MEDIUM - based on training knowledge about browser limits. BraTS volume sizes verified from codebase.

---

### Pitfall 4: Window/Level Applied to Wrong Data Range

**What goes wrong:** Adjusting window/level has no visible effect, or produces all-black/all-white images.

**Why it happens:**
- Raw voxel values in MRI have arbitrary range (e.g., 0-32000)
- Window/level algorithms assume normalized or specific range
- Rescale Slope/Intercept from DICOM not applied
- Applying W/L before normalization instead of after

**Consequences:**
- Users cannot adjust contrast to see relevant anatomy
- Different modalities require different default W/L but all get same
- Tumors invisible because they fall outside displayable range

**Prevention:**
1. Always calculate min/max of actual loaded data
2. Store raw data, apply W/L only during display (shader)
3. Set sensible defaults per modality (T1, T2, FLAIR have different ranges)
4. Apply Rescale Slope/Intercept: `displayed = stored * slope + intercept`
5. Implement auto-windowing that calculates optimal W/L from histogram

**Detection (warning signs):**
- Dragging W/L control has no effect
- Images appear washed out or too dark across all patients
- Same W/L settings work for some modalities but not others

**Phase to address:** Phase 1 (Core rendering) - fundamental display feature

**Confidence:** MEDIUM - standard medical imaging development issue

---

### Pitfall 5: Segmentation Overlay Not Pixel-Aligned with Image

**What goes wrong:** Segmentation mask appears shifted by a few pixels, or "smeared" relative to the underlying MRI.

**Why it happens:**
- Segmentation has different matrix size than MRI modalities
- Resampling during inference changed voxel grid
- Using bilinear interpolation on discrete labels
- Different affine transforms not accounted for

**Consequences:**
- Segmentation appears to "halo" around actual tumor
- Clinical users lose trust in AI accuracy
- Difficult to debug because offset is subtle (1-3 pixels)

**Prevention:**
1. Verify segmentation and image have IDENTICAL dimensions before display
2. Use NEAREST-NEIGHBOR interpolation for segmentation (never linear!)
3. Compare affine matrices of segmentation and source image
4. Resample segmentation to match image grid on backend before serving
5. Test with synthetic "checkerboard" segmentation to detect pixel shifts

**Detection (warning signs):**
- Segmentation boundary appears blurry or anti-aliased
- Overlay visible in areas where no tumor exists
- Consistent offset direction across all patients

**Phase to address:** Phase 2 (Segmentation overlay) - requires image rendering to be correct first

**Confidence:** HIGH - referenced in codebase. See `code/inference.py:368-372` warning about shape mismatch.

---

## Moderate Pitfalls

Mistakes that cause delays or technical debt. Address in middle phases.

### Pitfall 6: WebGL Context Loss and Recovery

**What goes wrong:** Canvas goes black after tab is backgrounded, or after GPU driver update/crash.

**Why it happens:**
- Browsers can destroy WebGL context to reclaim GPU memory
- Event listener for `webglcontextlost` not implemented
- Textures and shaders not recreated after context restore
- State stored in GPU only, not mirrored in JavaScript

**Prevention:**
1. Add `webglcontextlost` and `webglcontextrestored` event listeners
2. Store all texture data in CPU-side TypedArrays
3. Implement `reinitialize()` function that recreates all GPU resources
4. Test by calling `canvas.getContext().lose()` in development

**Phase to address:** Phase 2 - robustness and error handling

**Confidence:** MEDIUM - standard WebGL development concern

---

### Pitfall 7: Inefficient Shader for Medical Imaging

**What goes wrong:** Frame rate drops below 30fps when adjusting window/level or scrolling.

**Why it happens:**
- Using CPU-side per-pixel operations instead of shaders
- Redrawing entire canvas instead of dirty regions
- Not using hardware texture sampling for W/L lookup
- Creating new textures on every frame

**Prevention:**
1. Implement W/L as fragment shader operation (single texture lookup)
2. Use texture atlases to batch slice uploads
3. Profile with Chrome DevTools GPU timeline
4. Target 60fps for interactions (16ms frame budget)

**Phase to address:** Phase 3 - performance optimization

**Confidence:** MEDIUM - standard WebGL performance pattern

---

### Pitfall 8: Color Lookup Table (LUT) Precision Issues

**What goes wrong:** Segmentation colors appear different than specified, or gradients have visible banding.

**Why it happens:**
- Using 8-bit color channels for medical data requiring higher precision
- Gamma correction not applied consistently
- sRGB vs linear color space confusion
- CIELAB to RGB conversion done incorrectly

**Prevention:**
1. Use Float32 textures for intermediate color calculations
2. Apply gamma correction (2.2) only at final display step
3. Test LUT output against reference implementation
4. For segmentation, verify colors match spec (existing: ET=red, SNFH=yellow, NETC=green, RC=blue)

**Phase to address:** Phase 2 (Segmentation overlay)

**Confidence:** HIGH - colors specified in codebase at `api/dicom_converter.py:280-285`

---

### Pitfall 9: Touch/Mobile Input Handling

**What goes wrong:** Pinch-to-zoom, scroll, and gestures conflict with each other or with browser defaults.

**Why it happens:**
- Mouse events only, no touch event handlers
- `preventDefault()` not called, browser captures gestures
- Pointer events not normalized across devices
- Single-finger vs two-finger gestures not distinguished

**Prevention:**
1. Use Pointer Events API (unified mouse/touch/pen)
2. Implement gesture recognizer for pan/zoom/rotate
3. Add `touch-action: none` CSS to canvas
4. Test on actual tablet device, not just Chrome emulation

**Phase to address:** Phase 3 (if mobile support added later)

**Confidence:** LOW - may be out of scope per PROJECT.md (desktop focus for v1)

---

### Pitfall 10: CORS and Mixed Content Blocking

**What goes wrong:** Viewer works in development but fails in production. Images fail to load with no visible error.

**Why it happens:**
- Backend CORS headers not configured for production domain
- HTTPS frontend loading from HTTP backend
- Credentials not included in fetch requests
- Preflight OPTIONS requests failing silently

**Prevention:**
1. Configure CORS headers on backend from day one
2. Use same-origin deployment or explicit CORS whitelist
3. Always use HTTPS, even in development (self-signed cert)
4. Monitor Network tab for blocked requests during testing

**Phase to address:** Phase 3 (deployment) or address incrementally

**Confidence:** MEDIUM - standard web development issue

---

## Minor Pitfalls

Mistakes that cause annoyance but are fixable. Address as encountered.

### Pitfall 11: Scroll Direction Inconsistency

**What goes wrong:** Scrolling through slices goes opposite direction from user expectation.

**Why it happens:**
- Different conventions for "up" scroll (toward head vs toward feet)
- Slice ordering determined by arbitrary axis
- Natural scroll vs reverse scroll OS settings

**Prevention:**
1. Provide user preference for scroll direction
2. Default to radiological convention (scroll up = toward head)
3. Show slice position indicator (e.g., "Slice 42/155")

**Phase to address:** Phase 1 - easy to add upfront

**Confidence:** LOW - user preference issue

---

### Pitfall 12: Missing Loading States and Error Feedback

**What goes wrong:** User stares at blank canvas not knowing if loading or failed.

**Why it happens:**
- Async loading with no progress indicator
- Errors caught and silently ignored
- No visual feedback during computation

**Prevention:**
1. Show loading spinner with percentage
2. Display human-readable error messages
3. Add timeout with retry option
4. Log errors to console with stack trace for debugging

**Phase to address:** Phase 1 - add to all async operations

**Confidence:** MEDIUM - UX best practice

---

### Pitfall 13: Hardcoded Dimensions and Assumptions

**What goes wrong:** Viewer works for BraTS data but crashes on other MRI datasets.

**Why it happens:**
- Assuming 240x240x155 dimensions
- Hardcoding 4 modalities
- Expecting specific file naming conventions

**Prevention:**
1. Read dimensions from data, don't assume
2. Handle variable number of modalities
3. Make file patterns configurable
4. Test with at least one non-BraTS dataset

**Phase to address:** Phase 3 - generalization, or defer

**Confidence:** HIGH - BraTS-specific patterns visible in codebase (`code/data_handling.py`)

---

## Phase-Specific Warnings

Summary of which pitfalls to address in each development phase.

| Phase | Likely Pitfall | Mitigation |
|-------|---------------|------------|
| Phase 1: Core Rendering | Coordinate system confusion (RAS/LPS) | Establish convention first, create transformer utility |
| Phase 1: Core Rendering | ImagePosition/Orientation math errors | Unit test geometry calculations extensively |
| Phase 1: Core Rendering | Window/level data range mismatch | Calculate actual data range, don't assume |
| Phase 2: Segmentation | Overlay pixel misalignment | Verify dimensions match, use nearest-neighbor |
| Phase 2: Segmentation | Color LUT precision | Test colors against design spec |
| Phase 2: Performance | Memory exhaustion | Implement lazy loading, monitor heap |
| Phase 2: Performance | WebGL context loss | Add event handlers, store state CPU-side |
| Phase 3: Polish | Shader performance | Profile, move W/L to GPU |
| Phase 3: Deployment | CORS blocking | Configure headers before deployment |

---

## Sources

**Codebase analysis (HIGH confidence):**
- `api/dicom_converter.py` - Existing geometry conversion logic, coordinate handling
- `.planning/codebase/CONCERNS.md` - Documented FrameOfReferenceUID fragility, shape mismatch warnings
- `code/inference.py` - Shape mismatch handling between prediction and segmentation
- `.planning/PROJECT.md` - Target features and constraints

**Training knowledge (MEDIUM confidence):**
- NIfTI/DICOM coordinate conventions (RAS+ vs LPS+)
- WebGL memory management patterns
- Medical imaging viewer development patterns
- Browser memory limits and garbage collection behavior

**Not verified (LOW confidence, flagged for validation):**
- Specific browser memory limits (cited ~2GB Chrome, ~500MB mobile)
- Exact frame rate impact of CPU vs GPU window/level
- Touch event handling specifics for medical imaging gestures

---

*Pitfalls audit: 2026-01-20*
*Research method: Codebase analysis + domain expertise. WebSearch unavailable.*
