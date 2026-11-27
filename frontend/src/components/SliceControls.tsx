import { useViewerStore } from '../store/viewer-store';

/**
 * SliceControls Component
 *
 * Provides slice navigation controls:
 * - Slider for direct slice selection
 * - Previous/Next buttons
 *
 * Keyboard shortcuts (ArrowUp/Down, W/S) are handled once, in KeyboardShortcuts; the
 * scroll wheel is handled in VolumeViewer.
 */
export default function SliceControls() {
  const { sliceIndex, totalSlices, nextSlice, prevSlice, setSliceIndex } =
    useViewerStore();

  if (totalSlices === 0) return null;

  return (
    <div className="flex items-center gap-4 rounded-lg border border-clinical-border bg-clinical-navy/95 px-6 py-3 shadow-xl backdrop-blur">
      {/* Previous Button */}
      <button
        onClick={prevSlice}
        disabled={sliceIndex === 0}
        className="rounded bg-clinical-blue px-3 py-1.5 text-sm font-medium transition hover:bg-clinical-accent disabled:opacity-30 disabled:cursor-not-allowed"
        aria-label="Previous slice"
      >
        ←
      </button>

      {/* Slice Indicator */}
      <div className="mono text-sm font-medium">
        {sliceIndex + 1} / {totalSlices}
      </div>

      {/* Slider */}
      <input
        type="range"
        min={0}
        max={totalSlices - 1}
        value={sliceIndex}
        onChange={(e) => setSliceIndex(parseInt(e.target.value, 10))}
        className="h-2 w-64 cursor-pointer appearance-none rounded-lg bg-clinical-border"
        style={{
          background: `linear-gradient(to right, #533483 0%, #533483 ${
            ((sliceIndex + 1) / totalSlices) * 100
          }%, #334e68 ${((sliceIndex + 1) / totalSlices) * 100}%, #334e68 100%)`,
        }}
      />

      {/* Next Button */}
      <button
        onClick={nextSlice}
        disabled={sliceIndex === totalSlices - 1}
        className="rounded bg-clinical-blue px-3 py-1.5 text-sm font-medium transition hover:bg-clinical-accent disabled:opacity-30 disabled:cursor-not-allowed"
        aria-label="Next slice"
      >
        →
      </button>

      {/* Keyboard Hint */}
      <div className="mono ml-2 text-xs text-clinical-text-dim">
        ↑↓ or W/S
      </div>
    </div>
  );
}
