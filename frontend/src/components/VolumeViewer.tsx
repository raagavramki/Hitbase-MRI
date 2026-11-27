import { useEffect, useRef, useCallback, useState } from 'react';
import { useViewerStore } from '../store/viewer-store';
import { useSliceData } from '../hooks/useSliceData';
import { useVolumeMetadata, useSegmentationColormap } from '../hooks/useVolumeData';
import { AXIS_MAP } from '../types/api';

/**
 * VolumeViewer Component
 *
 * Renders 2D MRI slices on a canvas with Window/Level adjustment,
 * zoom, and pan capabilities. Overlays segmentation with per-region
 * visibility and opacity control.
 *
 * Orientation: the server sends every slice already oriented for display (row 0 =
 * top of the screen, column 0 = left) together with the anatomical letters for the
 * four edges. This component draws the rows as received and prints those letters;
 * it never assumes an orientation itself.
 *
 * The segmentation is drawn with nearest-neighbor scaling, because interpolating
 * label values would invent labels along region borders. It is blended pixel for
 * pixel, so its slice must have the same dimensions as the MR slice.
 */
export default function VolumeViewer() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const {
    activeVolumeId,
    activeSegmentationId,
    sliceIndex,
    axis,
    windowLevel,
    zoom,
    pan,
    totalSlices,
    setPan,
    setWindowLevel,
    setSliceIndex,
    setTotalSlices,
    segmentationVisible,
    segmentationOpacity,
    segmentVisibility,
  } = useViewerStore();

  // Track mouse state for W/L and pan interactions
  const [isDragging, setIsDragging] = useState(false);
  const [dragMode, setDragMode] = useState<'wl' | 'pan' | null>(null);
  const dragStartRef = useRef<{ x: number; y: number; wc: number; ww: number; panX: number; panY: number } | null>(null);

  // Fetch volume metadata (display-oriented geometry and W/L defaults)
  const { data: metadata, isLoading: isLoadingMetadata } = useVolumeMetadata(
    activeVolumeId!,
    !!activeVolumeId
  );

  // Number of slices along the viewed axis, from the display-oriented shape. The
  // sidebar seeds the store from the stored array shape, which is a different number
  // for files stored in another axis order, so slices are only requested once the
  // store agrees with the server.
  const axisSlices = metadata ? metadata.shape[AXIS_MAP[axis]] : null;
  const sliceRangeReady = axisSlices !== null && axisSlices === totalSlices;

  useEffect(() => {
    if (axisSlices !== null && axisSlices !== totalSlices) {
      setTotalSlices(axisSlices);
      setSliceIndex(Math.floor(axisSlices / 2)); // Start at middle slice
    }
  }, [axisSlices, totalSlices, setTotalSlices, setSliceIndex]);

  // Fetch current MR slice data
  const { data: sliceData, isLoading: isLoadingSlice } = useSliceData({
    volumeId: activeVolumeId!,
    axis,
    index: sliceIndex,
    enabled: !!activeVolumeId && sliceRangeReady,
  });

  // Fetch segmentation slice data (slice by slice, like the MR)
  const { data: segSliceData, isLoading: isLoadingSegSlice } = useSliceData({
    volumeId: activeSegmentationId!,
    axis,
    index: sliceIndex,
    enabled: !!activeSegmentationId && segmentationVisible && sliceRangeReady,
  });

  // Fetch segmentation colormap
  const { data: colormap } = useSegmentationColormap(activeSegmentationId, !!activeSegmentationId);

  const isLoading =
    isLoadingMetadata || isLoadingSlice || (segmentationVisible && isLoadingSegSlice);

  // Edge letters sent with the slice; undefined (nothing drawn) if the server sent none
  const orientation = sliceData?.metadata.orientation;

  // Update window/level from metadata when volume changes
  useEffect(() => {
    if (metadata) {
      setWindowLevel(metadata.window_center, metadata.window_width);
    }
  }, [metadata, setWindowLevel]);

  /**
   * Apply Window/Level transformation to intensity value
   */
  const applyWindowLevel = useCallback((intensity: number, center: number, width: number): number => {
    const lower = center - width / 2;
    const upper = center + width / 2;

    if (intensity <= lower) return 0;
    if (intensity >= upper) return 255;

    return ((intensity - lower) / width) * 255;
  }, []);

  /**
   * Convert hex color to RGB array
   */
  const hexToRgb = useCallback((hex: string): [number, number, number] => {
    const result = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
    return result
      ? [parseInt(result[1], 16), parseInt(result[2], 16), parseInt(result[3], 16)]
      : [255, 255, 255];
  }, []);

  /**
   * Render MR slice with segmentation overlay
   *
   * The slice is drawn row by row as received (already display-oriented by the
   * server). The overlay is only blended if its dimensions match the MR slice,
   * and scaling uses nearest-neighbor so label borders stay exact.
   */
  const renderSlice = useCallback(() => {
    if (!canvasRef.current || !sliceData) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d', { willReadFrequently: false });
    if (!ctx) return;

    const mrData = sliceData.data;
    const mrShape = sliceData.metadata.shape;
    const [height, width] = mrShape;

    // Set canvas size to match slice dimensions
    canvas.width = width;
    canvas.height = height;

    // Create ImageData
    const imageData = ctx.createImageData(width, height);
    const pixels = imageData.data;

    // Step 1: Render MR slice with Window/Level (grayscale)
    for (let i = 0; i < mrData.length; i++) {
      const intensity = mrData[i];
      const displayValue = applyWindowLevel(
        intensity,
        windowLevel.center,
        windowLevel.width
      );

      const pixelIndex = i * 4;
      pixels[pixelIndex] = displayValue;     // R
      pixels[pixelIndex + 1] = displayValue; // G
      pixels[pixelIndex + 2] = displayValue; // B
      pixels[pixelIndex + 3] = 255;          // A (fully opaque)
    }

    // Step 2: Overlay segmentation if available and visible
    if (
      segmentationVisible &&
      segSliceData &&
      colormap &&
      activeSegmentationId
    ) {
      const segData = segSliceData.data;
      const segShape = segSliceData.metadata.shape;
      const [segHeight, segWidth] = segShape;

      // The overlay is blended index for index, so the dimensions must match
      if (segWidth !== width || segHeight !== height) {
        console.error(
          `Segmentation dimensions mismatch! MR: ${width}x${height}, Seg: ${segWidth}x${segHeight}`
        );
        // Still render MR without overlay
      } else {
        // Build colormap lookup (label -> RGB)
        const colorLookup: Record<number, [number, number, number]> = {};
        for (const segment of colormap.segments) {
          colorLookup[segment.label] = hexToRgb(segment.color);
        }

        // Overlay segmentation with alpha blending
        for (let i = 0; i < segData.length; i++) {
          const label = Math.round(segData[i]); // Segmentation labels are integers

          // Skip if label is 0 (background) or segment is not visible
          if (label === 0 || !segmentVisibility[label]) continue;

          // Get color for this label
          const color = colorLookup[label];
          if (!color) continue; // Unknown label

          const pixelIndex = i * 4;
          const [r, g, b] = color;

          // Alpha blending: newColor = segColor * alpha + mrColor * (1 - alpha)
          const alpha = segmentationOpacity;
          const mrR = pixels[pixelIndex];
          const mrG = pixels[pixelIndex + 1];
          const mrB = pixels[pixelIndex + 2];

          pixels[pixelIndex] = mrR * (1 - alpha) + r * alpha;
          pixels[pixelIndex + 1] = mrG * (1 - alpha) + g * alpha;
          pixels[pixelIndex + 2] = mrB * (1 - alpha) + b * alpha;
          // Alpha channel stays 255 (fully opaque)
        }
      }
    }

    // Clear and draw
    ctx.clearRect(0, 0, width, height);

    // Use nearest-neighbor interpolation (smoothing would blur label borders)
    ctx.imageSmoothingEnabled = false;

    ctx.putImageData(imageData, 0, 0);
  }, [
    sliceData,
    segSliceData,
    windowLevel,
    segmentationVisible,
    segmentationOpacity,
    segmentVisibility,
    colormap,
    activeSegmentationId,
    applyWindowLevel,
    hexToRgb,
  ]);

  // Re-render when any dependency changes
  useEffect(() => {
    renderSlice();
  }, [renderSlice]);

  /**
   * Mouse wheel for slice navigation (scroll through slices)
   */
  const handleWheel = useCallback((e: WheelEvent) => {
    e.preventDefault();
    // Scroll down = next slice, scroll up = previous slice
    const delta = e.deltaY > 0 ? 1 : -1;
    const newIndex = Math.max(0, Math.min(totalSlices - 1, sliceIndex + delta));
    setSliceIndex(newIndex);
  }, [sliceIndex, totalSlices, setSliceIndex]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    container.addEventListener('wheel', handleWheel, { passive: false });
    return () => container.removeEventListener('wheel', handleWheel);
  }, [handleWheel]);

  /**
   * Mouse down - start W/L or pan
   */
  const handleMouseDown = useCallback((e: React.MouseEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    setIsDragging(true);

    // Left click = W/L, Middle/Right click = Pan
    const mode = e.button === 0 ? 'wl' : 'pan';
    setDragMode(mode);

    dragStartRef.current = {
      x: e.clientX,
      y: e.clientY,
      wc: windowLevel.center,
      ww: windowLevel.width,
      panX: pan.x,
      panY: pan.y,
    };
  }, [windowLevel, pan]);

  /**
   * Mouse move - adjust W/L or pan
   */
  const handleMouseMove = useCallback((e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!isDragging || !dragStartRef.current) return;

    const deltaX = e.clientX - dragStartRef.current.x;
    const deltaY = e.clientY - dragStartRef.current.y;

    if (dragMode === 'wl') {
      // W/L adjustment: horizontal = width, vertical = center
      const newWidth = Math.max(1, dragStartRef.current.ww + deltaX * 4);
      const newCenter = dragStartRef.current.wc - deltaY * 4;
      setWindowLevel(newCenter, newWidth);
    } else if (dragMode === 'pan') {
      // Pan adjustment
      setPan(
        dragStartRef.current.panX + deltaX,
        dragStartRef.current.panY + deltaY
      );
    }
  }, [isDragging, dragMode, setWindowLevel, setPan]);

  /**
   * Mouse up - end drag
   */
  const handleMouseUp = useCallback(() => {
    setIsDragging(false);
    setDragMode(null);
    dragStartRef.current = null;
  }, []);

  // Global mouse up handler
  useEffect(() => {
    if (isDragging) {
      window.addEventListener('mouseup', handleMouseUp);
      return () => window.removeEventListener('mouseup', handleMouseUp);
    }
  }, [isDragging, handleMouseUp]);

  return (
    <div
      ref={containerRef}
      className="relative flex h-full w-full items-center justify-center p-4"
      style={{ cursor: isDragging ? (dragMode === 'wl' ? 'crosshair' : 'grabbing') : 'crosshair' }}
    >
      {isLoading && (
        <div className="absolute inset-0 flex items-center justify-center bg-black/50">
          <div className="text-clinical-text-dim">Loading slice...</div>
        </div>
      )}

      {sliceData && (
        <>
          <canvas
            ref={canvasRef}
            className="w-auto object-contain"
            style={{
              // Fill the viewport height, leaving room for the orientation letters and
              // the slice controls; the width follows from the slice's aspect ratio.
              height: 'calc(100% - 220px)',
              maxWidth: '100%',
              transform: `scale(${zoom}) translate(${pan.x / zoom}px, ${pan.y / zoom}px)`,
              transformOrigin: 'center center',
              imageRendering: 'pixelated', // Nearest-neighbor scaling
            }}
            onMouseDown={handleMouseDown}
            onMouseMove={handleMouseMove}
            onContextMenu={(e) => e.preventDefault()}
          />

          {/* Orientation labels: the letters the server sent with this slice */}
          {orientation && (
            <>
              <div className="absolute left-4 top-1/2 -translate-y-1/2 mono text-sm font-semibold text-clinical-text-dim">
                {orientation.left}
              </div>
              <div className="absolute right-4 top-1/2 -translate-y-1/2 mono text-sm font-semibold text-clinical-text-dim">
                {orientation.right}
              </div>
              <div className="absolute left-1/2 top-4 -translate-x-1/2 mono text-sm font-semibold text-clinical-text-dim">
                {orientation.top}
              </div>
              <div className="absolute bottom-24 left-1/2 -translate-x-1/2 mono text-sm font-semibold text-clinical-text-dim">
                {orientation.bottom}
              </div>
            </>
          )}

          {/* Voxel Info Overlay (top-left) */}
          <div className="absolute left-4 top-4 mono rounded bg-black/70 px-3 py-2 text-xs backdrop-blur">
            <div>Slice: {sliceIndex + 1} / {totalSlices}</div>
            <div>W/L: {windowLevel.width.toFixed(0)} / {windowLevel.center.toFixed(0)}</div>
            {segmentationVisible && activeSegmentationId && (
              <div className="mt-1 text-green-400">Seg: ON</div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
