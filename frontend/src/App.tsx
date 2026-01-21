import { useState } from 'react';
import { useStudyList } from './hooks/useStudyList';
import { useViewerStore } from './store/viewer-store';
import VolumeViewer from './components/VolumeViewer';
import SliceControls from './components/SliceControls';
import WindowingControls from './components/WindowingControls';
import SegmentationOverlay from './components/SegmentationOverlay';
import PatientSidebar from './components/PatientSidebar';
import UploadModal from './components/UploadModal';
import KeyboardShortcuts from './components/KeyboardShortcuts';

export default function App() {
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const activeVolumeId = useViewerStore((state) => state.activeVolumeId);

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-clinical-darkest">
      {/* Global Keyboard Shortcuts */}
      <KeyboardShortcuts />

      {/* Patient/Study Sidebar */}
      <PatientSidebar onUploadClick={() => setUploadModalOpen(true)} />

      {/* Main Viewer Area */}
      <div className="flex flex-1 flex-col">
        {/* Top Control Bar */}
        <div className="flex items-center justify-between border-b border-clinical-border bg-clinical-navy px-6 py-3">
          <div className="flex items-center gap-6">
            <h1 className="text-xl font-semibold tracking-tight">
              Hitbase MRI Viewer
            </h1>
            {activeVolumeId && (
              <span className="mono text-sm text-clinical-text-dim">
                Volume ID: {activeVolumeId}
              </span>
            )}
          </div>

          {/* Windowing Controls */}
          <WindowingControls />
        </div>

        {/* Viewer Content */}
        <div className="flex flex-1 overflow-hidden">
          {/* Main Viewport */}
          <div className="relative flex flex-1 flex-col items-center justify-center bg-black">
            {activeVolumeId ? (
              <>
                <VolumeViewer />
                {/* Slice Controls Overlay */}
                <div className="absolute bottom-6 left-1/2 -translate-x-1/2">
                  <SliceControls />
                </div>
              </>
            ) : (
              <div className="text-center">
                <p className="text-clinical-text-dim text-lg">
                  No volume selected
                </p>
                <p className="text-clinical-text-dim mt-2 text-sm">
                  Select a study from the sidebar to begin
                </p>
              </div>
            )}
          </div>

          {/* Segmentation Controls Sidebar */}
          {activeVolumeId && (
            <div className="w-80 border-l border-clinical-border bg-clinical-navy">
              <SegmentationOverlay />
            </div>
          )}
        </div>
      </div>

      {/* Upload Modal */}
      {uploadModalOpen && (
        <UploadModal onClose={() => setUploadModalOpen(false)} />
      )}
    </div>
  );
}
