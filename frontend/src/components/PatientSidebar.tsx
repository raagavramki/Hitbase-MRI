import { useState } from 'react';
import { useStudyList, useDeleteStudy } from '../hooks/useStudyList';
import { useViewerStore } from '../store/viewer-store';
import type { Study, Series } from '../types/api';

interface PatientSidebarProps {
  onUploadClick: () => void;
}

/**
 * PatientSidebar Component
 *
 * Displays list of studies and allows selection of series to view.
 * Automatically detects and loads segmentation volumes when available.
 */
export default function PatientSidebar({ onUploadClick }: PatientSidebarProps) {
  const [selectedStudyId, setSelectedStudyId] = useState<string | null>(null);
  const { setActiveVolume, setTotalSlices, setSliceIndex, activeStudyId, clearActiveVolume } = useViewerStore();

  const { data: studiesData, isLoading, error } = useStudyList();
  const deleteMutation = useDeleteStudy();

  /**
   * Find segmentation volume in a study
   */
  const findSegmentationVolume = (study: Study): string | null => {
    for (const series of study.series) {
      // Look for SEG modality or "seg" in modality_type
      if (series.modality === 'SEG' || series.modality_type === 'seg') {
        if (series.volumes && series.volumes.length > 0) {
          return series.volumes[0].volume_id;
        }
      }
    }
    return null;
  };

  /**
   * Handle series selection
   */
  const handleSeriesSelect = (study: Study, series: Series) => {
    if (!series.volumes || series.volumes.length === 0) return;

    // Select first volume in series (MR modality)
    const volume = series.volumes[0];

    // Find segmentation volume if available
    const segmentationId = findSegmentationVolume(study);

    // Set active volume with segmentation
    setActiveVolume(volume.volume_id, study.study_id, segmentationId);
    // shape_z is the stored array depth, which is the axial slice count for the usual
    // storage orders. VolumeViewer corrects it from the volume metadata otherwise.
    setTotalSlices(volume.shape_z);
    setSliceIndex(Math.floor(volume.shape_z / 2)); // Start at middle slice
  };

  /**
   * Get readable modality display name
   */
  const getModalityLabel = (series: Series): string => {
    if (series.modality === 'SEG') return 'Segmentation';
    if (series.modality_type) {
      const typeMap: Record<string, string> = {
        t1n: 'T1',
        t1c: 'T1c (Contrast)',
        t2w: 'T2',
        t2f: 'T2-FLAIR',
      };
      return typeMap[series.modality_type] || series.modality_type.toUpperCase();
    }
    return series.modality;
  };

  /**
   * Handle study deletion
   */
  const handleDeleteStudy = async (e: React.MouseEvent, studyId: string) => {
    e.stopPropagation(); // Prevent expanding the study

    if (!confirm('Delete this study and all its files? This cannot be undone.')) {
      return;
    }

    try {
      await deleteMutation.mutateAsync(studyId);
      // Clear viewer if this was the active study
      if (activeStudyId === studyId) {
        clearActiveVolume();
      }
      // Clear selection if this was selected
      if (selectedStudyId === studyId) {
        setSelectedStudyId(null);
      }
    } catch (error) {
      console.error('Failed to delete study:', error);
      alert('Failed to delete study. See console for details.');
    }
  };

  return (
    <div className="flex h-full w-80 flex-col border-r border-clinical-border bg-clinical-navy">
      {/* Header */}
      <div className="border-b border-clinical-border p-4">
        <h2 className="text-lg font-semibold">Studies</h2>
        <button
          onClick={onUploadClick}
          className="mt-3 w-full rounded bg-clinical-accent px-4 py-2 text-sm font-medium transition hover:bg-clinical-blue"
        >
          + Upload NIfTI Files
        </button>
      </div>

      {/* Study List */}
      <div className="flex-1 overflow-y-auto p-4">
        {isLoading && (
          <div className="text-clinical-text-dim text-center text-sm">
            Loading studies...
          </div>
        )}

        {error && (
          <div className="rounded border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">
            Error loading studies
          </div>
        )}

        {studiesData && studiesData.studies.length === 0 && (
          <div className="text-clinical-text-dim text-center text-sm">
            No studies found. Upload NIfTI files to begin.
          </div>
        )}

        {studiesData && studiesData.studies.length > 0 && (
          <div className="space-y-3">
            {studiesData.studies.map((study: Study) => {
              const hasSegmentation = findSegmentationVolume(study) !== null;

              return (
                <div
                  key={study.study_id}
                  className="rounded-lg border border-clinical-border bg-clinical-darkest transition hover:border-clinical-accent/50"
                >
                  {/* Study Header */}
                  <div className="flex items-start">
                    <button
                      onClick={() =>
                        setSelectedStudyId(
                          selectedStudyId === study.study_id ? null : study.study_id
                        )
                      }
                      className="flex-1 p-3 text-left"
                    >
                      <div className="flex items-center justify-between">
                        <div className="mono text-sm font-semibold">
                          {study.patient?.patient_name || study.patient_id}
                        </div>
                        {hasSegmentation && (
                          <span className="rounded bg-clinical-accent/20 px-2 py-0.5 text-xs text-clinical-accent">
                            SEG
                          </span>
                        )}
                      </div>
                      <div className="mono mt-1 text-xs text-clinical-text-dim">
                        {study.study_date
                          ? new Date(study.study_date).toLocaleDateString()
                          : 'Upload ' + new Date().toLocaleDateString()}
                      </div>
                      {study.description && (
                        <div className="mt-1 text-xs text-clinical-text-dim">
                          {study.description}
                        </div>
                      )}
                    </button>
                    {/* Delete Button */}
                    <button
                      onClick={(e) => handleDeleteStudy(e, study.study_id)}
                      disabled={deleteMutation.isPending}
                      className="p-2 mt-1 mr-1 text-clinical-text-dim hover:text-red-400 transition disabled:opacity-50"
                      title="Delete study"
                    >
                      <svg
                        xmlns="http://www.w3.org/2000/svg"
                        className="h-4 w-4"
                        fill="none"
                        viewBox="0 0 24 24"
                        stroke="currentColor"
                        strokeWidth={2}
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                        />
                      </svg>
                    </button>
                  </div>

                  {/* Series List (expanded) */}
                  {selectedStudyId === study.study_id && (
                    <div className="border-t border-clinical-border p-3">
                      <div className="text-xs font-semibold text-clinical-text-dim mb-2">
                        MR Series
                      </div>
                      <div className="space-y-2">
                        {study.series
                          .filter((series) => series.modality !== 'SEG') // Hide SEG from series list (auto-loaded)
                          .map((series: Series) => (
                            <button
                              key={series.series_id}
                              onClick={() => handleSeriesSelect(study, series)}
                              className="mono w-full rounded bg-clinical-blue/30 px-3 py-2 text-left text-xs transition hover:bg-clinical-accent/50"
                            >
                              <div className="font-semibold">
                                {getModalityLabel(series)}
                              </div>
                              <div className="text-clinical-text-dim mt-0.5">
                                {series.num_instances} slices
                                {series.volumes && series.volumes.length > 0 && (
                                  <span className="ml-1">
                                    · {series.volumes[0].shape_x}×{series.volumes[0].shape_y}
                                  </span>
                                )}
                              </div>
                            </button>
                          ))}
                      </div>

                      {/* Segmentation Info */}
                      {hasSegmentation && (
                        <div className="mono mt-3 rounded bg-clinical-accent/10 px-3 py-2 text-xs text-clinical-accent">
                          <div className="font-semibold">✓ Segmentation Available</div>
                          <div className="text-clinical-text-dim mt-0.5">
                            Auto-loaded with MR series
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
