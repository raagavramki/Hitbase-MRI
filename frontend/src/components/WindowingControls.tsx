import { useViewerStore } from '../store/viewer-store';

/**
 * WindowingControls Component
 *
 * Provides Window/Level adjustment controls:
 * - Preset buttons (Brain, Bone, Soft Tissue)
 * - Reset button to restore defaults
 * - Display current W/L values
 */
export default function WindowingControls() {
  const { windowLevel, setWindowLevel, resetWindowLevel } = useViewerStore();

  const presets = [
    { name: 'Brain', width: 80, center: 40 },
    { name: 'Bone', width: 2000, center: 400 },
    { name: 'Soft Tissue', width: 400, center: 40 },
  ];

  return (
    <div className="flex items-center gap-4">
      {/* Current W/L Display */}
      <div className="mono text-sm">
        <span className="text-clinical-text-dim">W/L:</span>{' '}
        <span className="font-semibold">
          {windowLevel.width.toFixed(0)} / {windowLevel.center.toFixed(0)}
        </span>
      </div>

      {/* Preset Buttons */}
      <div className="flex gap-2">
        {presets.map((preset) => (
          <button
            key={preset.name}
            onClick={() => setWindowLevel(preset.center, preset.width)}
            className="rounded bg-clinical-blue px-3 py-1.5 text-xs font-medium transition hover:bg-clinical-accent"
          >
            {preset.name}
          </button>
        ))}
      </div>

      {/* Reset Button */}
      <button
        onClick={resetWindowLevel}
        className="mono rounded border border-clinical-border px-3 py-1.5 text-xs font-medium transition hover:bg-clinical-blue"
        title="Reset to default W/L (R)"
      >
        Reset
      </button>

      {/* Mouse Drag Hint */}
      <div className="mono text-xs text-clinical-text-dim">
        Drag on image to adjust
      </div>
    </div>
  );
}
