import { useViewerStore } from '../store/viewer-store';
import { useSegmentationColormap } from '../hooks/useVolumeData';
import { useStudyList } from '../hooks/useStudyList';

// Full names for the BraTS 2024 regions, used when the API colormap has no description.
const SEGMENT_DESCRIPTIONS: Record<string, string> = {
  NETC: 'Non-Enhancing Tumor Core',
  SNFH: 'Surrounding FLAIR Hyperintensity',
  ET: 'Enhancing Tissue',
  RC: 'Resection Cavity',
};

/**
 * SegmentationOverlay Component
 *
 * Controls for segmentation visualization:
 * - Global toggle on/off
 * - Per-region toggles (NETC, SNFH, ET, RC)
 * - Opacity slider
 * - Color legend
 */
export default function SegmentationOverlay() {
  const {
    activeSegmentationId,
    segmentationVisible,
    segmentationOpacity,
    segmentVisibility,
    toggleSegmentation,
    setSegmentationOpacity,
    toggleSegment,
  } = useViewerStore();

  // Fetch segmentation colormap from API
  const { data: colormap, isLoading } = useSegmentationColormap(
    activeSegmentationId,
    !!activeSegmentationId
  );

  // Free-text description recorded for the segmentation series at upload. It is the
  // only stored hint about where a mask comes from: the database has no field that
  // tells a ground-truth mask from a model prediction.
  const { data: studiesData } = useStudyList();
  const segmentationDescription = studiesData?.studies
    .flatMap((study) => study.series)
    .find((series) => series.volumes?.some((v) => v.volume_id === activeSegmentationId))
    ?.description;

  // Fallback to default BraTS labels if no colormap yet
  const segments = colormap?.segments || [
    // BraTS 2024 GLI label values: 1=NETC, 2=SNFH, 3=ET, 4=RC
    { label: 1, name: 'NETC', description: 'Non-Enhancing Tumor Core', color: '#6bcf7f', opacity: 0.6 },
    { label: 2, name: 'SNFH', description: 'Surrounding FLAIR Hyperintensity', color: '#ffd93b', opacity: 0.6 },
    { label: 3, name: 'ET', description: 'Enhancing Tissue', color: '#ff3b3b', opacity: 0.6 },
    { label: 4, name: 'RC', description: 'Resection Cavity', color: '#4d9de0', opacity: 0.6 },
  ];

  if (!activeSegmentationId) {
    return (
      <div className="flex h-full flex-col p-6">
        <div className="text-clinical-text-dim text-center text-sm">
          No segmentation available for this study.
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col p-6">
      {/* Header */}
      <div className="mb-6">
        <h2 className="text-lg font-semibold">Segmentation Overlay</h2>
        <p className="mono mt-1 text-xs text-clinical-text-dim">
          {isLoading ? 'Loading...' : 'BraTS Tumor Regions'}
        </p>
        {segmentationDescription && (
          <p className="mono mt-1 text-xs text-clinical-text-dim">
            Series: {segmentationDescription}
          </p>
        )}
      </div>

      {/* Global Toggle */}
      <div className="mb-6 flex items-center justify-between rounded-lg border border-clinical-border bg-clinical-darkest p-4">
        <span className="font-medium">Show Overlay</span>
        <button
          onClick={toggleSegmentation}
          className={`relative h-6 w-11 rounded-full transition ${
            segmentationVisible ? 'bg-clinical-accent' : 'bg-clinical-border'
          }`}
          aria-label={segmentationVisible ? 'Hide segmentation' : 'Show segmentation'}
        >
          <div
            className={`absolute top-0.5 h-5 w-5 rounded-full bg-white transition-transform ${
              segmentationVisible ? 'translate-x-5' : 'translate-x-0.5'
            }`}
          />
        </button>
      </div>

      {/* Opacity Slider */}
      <div className="mb-6">
        <div className="mb-2 flex items-center justify-between">
          <label className="text-sm font-medium">Opacity</label>
          <span className="mono text-xs text-clinical-text-dim">
            {(segmentationOpacity * 100).toFixed(0)}%
          </span>
        </div>
        <input
          type="range"
          min={0}
          max={100}
          value={segmentationOpacity * 100}
          onChange={(e) => setSegmentationOpacity(parseInt(e.target.value, 10) / 100)}
          disabled={!segmentationVisible}
          className="h-2 w-full cursor-pointer appearance-none rounded-lg bg-clinical-border disabled:opacity-30"
          style={{
            background: segmentationVisible
              ? `linear-gradient(to right, #533483 0%, #533483 ${segmentationOpacity * 100}%, #334e68 ${segmentationOpacity * 100}%, #334e68 100%)`
              : undefined,
          }}
        />
      </div>

      {/* Per-Region Toggles */}
      <div className="flex-1 overflow-y-auto">
        <h3 className="mb-3 text-sm font-semibold text-clinical-text-dim">
          Tumor Regions
        </h3>
        {isLoading ? (
          <div className="text-clinical-text-dim text-center text-sm">Loading segments...</div>
        ) : (
          <div className="space-y-3">
            {segments.map((segment) => (
              <div
                key={segment.label}
                className="flex items-center gap-3 rounded-lg border border-clinical-border bg-clinical-darkest p-3 transition hover:border-clinical-accent/50"
              >
                {/* Checkbox */}
                <input
                  type="checkbox"
                  checked={segmentVisibility[segment.label] !== false}
                  onChange={() => toggleSegment(segment.label)}
                  disabled={!segmentationVisible}
                  className="h-4 w-4 cursor-pointer rounded border-clinical-border disabled:opacity-30"
                />

                {/* Color Indicator */}
                <div
                  className="h-4 w-4 rounded"
                  style={{ backgroundColor: segment.color }}
                />

                {/* Label */}
                <div className="flex-1">
                  <div className="mono text-sm font-semibold">{segment.name}</div>
                  <div className="text-xs text-clinical-text-dim">
                    {segment.description ?? SEGMENT_DESCRIPTIONS[segment.name]}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Keyboard Shortcuts Hint */}
      <div className="mono mt-6 rounded border border-clinical-border bg-clinical-darkest p-3 text-xs text-clinical-text-dim">
        <div className="mb-1 font-semibold">Shortcuts:</div>
        <div>Space - Toggle overlay</div>
        <div>1-4 - Toggle regions</div>
        <div>R - Reset W/L</div>
      </div>
    </div>
  );
}
