/**
 * Viewer State Management (Zustand)
 *
 * Centralized state for the MRI viewer application.
 * Handles volume selection, slice navigation, windowing, and segmentation display.
 */

import { create } from 'zustand';
import type { Axis } from '@/types/api';

// ==================== Window/Level State ====================

export interface WindowLevelState {
  center: number;
  width: number;
}

// ==================== Segmentation State ====================

export interface SegmentVisibility {
  [segmentLabel: number]: boolean;
}

// ==================== Viewer State ====================

export interface ViewerState {
  // Active volume
  activeVolumeId: string | null;
  activeSegmentationId: string | null;
  activeStudyId: string | null;

  // Slice navigation
  sliceIndex: number;
  totalSlices: number;
  axis: Axis;

  // Window/Level
  windowLevel: WindowLevelState;
  defaultWindowLevel: WindowLevelState | null;

  // Segmentation overlay
  segmentationVisible: boolean;
  segmentationOpacity: number; // 0-1
  segmentVisibility: SegmentVisibility;

  // Viewport transforms
  zoom: number;
  pan: { x: number; y: number };

  // UI state
  isSidebarOpen: boolean;
  isUploadModalOpen: boolean;
  isLoading: boolean;

  // Actions: Volume Selection
  setActiveVolume: (volumeId: string, studyId: string, segmentationId?: string | null) => void;
  clearActiveVolume: () => void;

  // Actions: Slice Navigation
  setSliceIndex: (index: number) => void;
  nextSlice: () => void;
  prevSlice: () => void;
  setTotalSlices: (total: number) => void;
  setAxis: (axis: Axis) => void;

  // Actions: Window/Level
  setWindowLevel: (center: number, width: number) => void;
  setDefaultWindowLevel: (center: number, width: number) => void;
  resetWindowLevel: () => void;
  adjustWindowLevel: (deltaCenter: number, deltaWidth: number) => void;

  // Actions: Segmentation
  toggleSegmentation: () => void;
  setSegmentationOpacity: (opacity: number) => void;
  toggleSegment: (label: number) => void;
  setSegmentVisibility: (label: number, visible: boolean) => void;
  setAllSegmentsVisible: (visible: boolean) => void;

  // Actions: Viewport
  setZoom: (zoom: number) => void;
  resetZoom: () => void;
  setPan: (x: number, y: number) => void;
  resetPan: () => void;
  resetViewport: () => void;

  // Actions: UI
  toggleSidebar: () => void;
  openUploadModal: () => void;
  closeUploadModal: () => void;
  setLoading: (loading: boolean) => void;
}

// ==================== Initial State ====================

const initialWindowLevel: WindowLevelState = {
  center: 2048,
  width: 4096,
};

const initialSegmentVisibility: SegmentVisibility = {
  1: true, // NETC
  2: true, // SNFH
  3: true, // ET
  4: true, // RC
};

// ==================== Store ====================

export const useViewerStore = create<ViewerState>((set, get) => ({
  // Initial state
  activeVolumeId: null,
  activeSegmentationId: null,
  activeStudyId: null,

  sliceIndex: 0,
  totalSlices: 100,
  axis: 'axial',

  windowLevel: { ...initialWindowLevel },
  defaultWindowLevel: null,

  segmentationVisible: true,
  segmentationOpacity: 0.6,
  segmentVisibility: { ...initialSegmentVisibility },

  zoom: 1,
  pan: { x: 0, y: 0 },

  isSidebarOpen: true,
  isUploadModalOpen: false,
  isLoading: false,

  // Volume Selection
  setActiveVolume: (volumeId, studyId, segmentationId) => {
    set({
      activeVolumeId: volumeId,
      activeStudyId: studyId,
      activeSegmentationId: segmentationId || null,
      sliceIndex: 0, // Reset to first slice
      // Reset viewport
      zoom: 1,
      pan: { x: 0, y: 0 },
    });
  },

  clearActiveVolume: () => {
    set({
      activeVolumeId: null,
      activeStudyId: null,
      activeSegmentationId: null,
      sliceIndex: 0,
    });
  },

  // Slice Navigation
  setSliceIndex: (index) => {
    const { totalSlices } = get();
    const clamped = Math.max(0, Math.min(index, totalSlices - 1));
    set({ sliceIndex: clamped });
  },

  nextSlice: () => {
    const { sliceIndex, totalSlices } = get();
    if (sliceIndex < totalSlices - 1) {
      set({ sliceIndex: sliceIndex + 1 });
    }
  },

  prevSlice: () => {
    const { sliceIndex } = get();
    if (sliceIndex > 0) {
      set({ sliceIndex: sliceIndex - 1 });
    }
  },

  setTotalSlices: (total) => {
    set({ totalSlices: total });
  },

  setAxis: (axis) => {
    set({ axis, sliceIndex: 0 }); // Reset slice when changing axis
  },

  // Window/Level
  setWindowLevel: (center, width) => {
    set({ windowLevel: { center, width } });
  },

  setDefaultWindowLevel: (center, width) => {
    set({
      defaultWindowLevel: { center, width },
      windowLevel: { center, width },
    });
  },

  resetWindowLevel: () => {
    const { defaultWindowLevel } = get();
    if (defaultWindowLevel) {
      set({ windowLevel: { ...defaultWindowLevel } });
    }
  },

  adjustWindowLevel: (deltaCenter, deltaWidth) => {
    const { windowLevel } = get();
    set({
      windowLevel: {
        center: windowLevel.center + deltaCenter,
        width: Math.max(1, windowLevel.width + deltaWidth),
      },
    });
  },

  // Segmentation
  toggleSegmentation: () => {
    set((state) => ({ segmentationVisible: !state.segmentationVisible }));
  },

  setSegmentationOpacity: (opacity) => {
    set({ segmentationOpacity: Math.max(0, Math.min(1, opacity)) });
  },

  toggleSegment: (label) => {
    set((state) => ({
      segmentVisibility: {
        ...state.segmentVisibility,
        [label]: !state.segmentVisibility[label],
      },
    }));
  },

  setSegmentVisibility: (label, visible) => {
    set((state) => ({
      segmentVisibility: {
        ...state.segmentVisibility,
        [label]: visible,
      },
    }));
  },

  setAllSegmentsVisible: (visible) => {
    const { segmentVisibility } = get();
    const updated = Object.keys(segmentVisibility).reduce(
      (acc, key) => {
        acc[Number(key)] = visible;
        return acc;
      },
      {} as SegmentVisibility
    );
    set({ segmentVisibility: updated });
  },

  // Viewport
  setZoom: (zoom) => {
    set({ zoom: Math.max(0.1, Math.min(10, zoom)) });
  },

  resetZoom: () => {
    set({ zoom: 1 });
  },

  setPan: (x, y) => {
    set({ pan: { x, y } });
  },

  resetPan: () => {
    set({ pan: { x: 0, y: 0 } });
  },

  resetViewport: () => {
    set({
      zoom: 1,
      pan: { x: 0, y: 0 },
    });
  },

  // UI
  toggleSidebar: () => {
    set((state) => ({ isSidebarOpen: !state.isSidebarOpen }));
  },

  openUploadModal: () => {
    set({ isUploadModalOpen: true });
  },

  closeUploadModal: () => {
    set({ isUploadModalOpen: false });
  },

  setLoading: (loading) => {
    set({ isLoading: loading });
  },
}));
