/**
 * API Response Types for Hitbase MRI Viewer
 *
 * Strictly typed interfaces matching backend Pydantic schemas.
 */

// ==================== Volume Metadata ====================

export interface VolumeMetadata {
  volume_id: string;
  study_id: string;
  series_id: string;
  modality: string;
  modality_type: string | null;

  // Geometry as arrays (per API contract)
  shape: [number, number, number]; // [x, y, z]
  spacing: [number, number, number]; // [x, y, z] in mm
  origin: [number, number, number]; // [x, y, z] in mm
  direction_cosines: number[]; // 9 values, row-major

  // Data properties
  data_type: string; // "float32" | "uint16" | "int16"
  min_value: number;
  max_value: number;

  // Windowing defaults (calculated from data range)
  window_center: number;
  window_width: number;

  // Segmentation linkage
  has_segmentation: boolean;
  segmentation_id: string | null;
}

// ==================== Binary Slice Response ====================

/**
 * Binary slice headers from backend
 * Per explicit binary contract (Phase 4A improvement)
 */
export interface SliceHeaders {
  'x-volume-shape': string; // "width,height" or "rows,cols"
  'x-volume-dtype': 'float32' | 'uint16' | 'int16';
  'x-slice-index': string;
  'x-slice-axis': 'axial' | 'coronal' | 'sagittal';
  'x-total-slices': string;
  'x-endian'?: 'little' | 'big'; // Added for Phase 4A
  'x-intensity-range'?: string; // "min,max" - optional debugging aid
  'content-length': string;
}

export interface ParsedSliceHeaders {
  shape: [number, number]; // [rows, cols]
  dtype: 'float32' | 'uint16' | 'int16';
  sliceIndex: number;
  axis: 'axial' | 'coronal' | 'sagittal';
  totalSlices: number;
  endian: 'little' | 'big';
  intensityRange?: [number, number]; // [min, max]
  contentLength: number;
}

// ==================== Study / Series ====================

export interface Volume {
  volume_id: string;
  shape_x: number;
  shape_y: number;
  shape_z: number;
  is_segmentation: boolean;
  segmentation_id: string | null;
}

export interface Series {
  series_id: string;
  modality: string;
  modality_type: string | null;
  description: string | null;
  num_instances: number;
  volumes: Volume[];
}

export interface PatientInStudy {
  patient_id: string;
  patient_name: string | null;
}

export interface Study {
  study_id: string;
  patient_id: string;
  patient: PatientInStudy | null;
  study_date: string | null;
  description: string | null;
  series: Series[];
  has_segmentation: boolean;
}

export interface StudyListResponse {
  studies: Study[];
}

// ==================== Patient ====================

export interface Patient {
  patient_id: string;
  patient_name: string | null;
  created_at: string;
}

export interface PatientListResponse {
  count: number;
  patients: Patient[];
}

// ==================== Segmentation Colormap ====================

export interface SegmentInfo {
  label: number;
  name: string;
  color: string; // Hex color "#RRGGBB"
  opacity: number; // 0.0-1.0
  description?: string; // Not sent by the API; filled from SEGMENT_DESCRIPTIONS in the UI
}

export interface SegmentationColormapResponse {
  segments: SegmentInfo[];
}

// ==================== Upload ====================

export interface UploadResponse {
  status: 'success' | 'error';
  patient_id: string;
  patient_created: boolean;
  study_id: string;
  volumes: Array<{
    volume_id: string;
    series_id: string;
    modality: string;
    modality_type: string | null;
    file_path: string;
  }>;
  has_segmentation: boolean;
}

// ==================== Slice Data ====================

/**
 * Slice data with metadata
 * Returned by API client after parsing binary response
 */
export interface SliceData {
  data: Float32Array | Uint16Array | Int16Array;
  metadata: ParsedSliceHeaders;
}

// ==================== API Error ====================

export interface APIError {
  detail: string;
  status?: number;
}

// ==================== Axis Type ====================

export type Axis = 'axial' | 'coronal' | 'sagittal';
export const AXIS_MAP: Record<Axis, number> = {
  sagittal: 0,
  coronal: 1,
  axial: 2,
};
