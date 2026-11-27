/**
 * API Client for Hitbase MRI Viewer
 *
 * Centralized API communication with:
 * - Vite proxy support (no CORS issues in dev)
 * - Binary data handling (ArrayBuffer)
 * - Header parsing (explicit binary contract)
 * - Type-safe wrappers
 *
 * All binary response headers are parsed explicitly.
 */

import type {
  VolumeMetadata,
  StudyListResponse,
  PatientListResponse,
  SegmentationColormapResponse,
  ParsedSliceHeaders,
  SliceOrientation,
  SliceData,
  UploadResponse,
  APIError,
  Axis,
} from '@/types/api';
import { AXIS_MAP } from '@/types/api';

// ==================== Base Configuration ====================

const API_BASE = '/api'; // Vite proxy handles this in dev

// ==================== Error Handling ====================

class APIClientError extends Error {
  constructor(
    public status: number,
    public detail: string
  ) {
    super(detail);
    this.name = 'APIClientError';
  }
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = `HTTP ${response.status}: ${response.statusText}`;
    try {
      const error: APIError = await response.json();
      detail = error.detail || detail;
    } catch {
      // Use default detail
    }
    throw new APIClientError(response.status, detail);
  }
  return response.json();
}

// ==================== Typed Fetch Wrappers ====================

export async function fetchJson<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${url}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
  });
  return handleResponse<T>(response);
}

export async function fetchArrayBuffer(url: string, options?: RequestInit): Promise<Response> {
  const response = await fetch(`${API_BASE}${url}`, options);
  if (!response.ok) {
    let detail = `HTTP ${response.status}: ${response.statusText}`;
    try {
      const error: APIError = await response.json();
      detail = error.detail || detail;
    } catch {
      // Use default detail
    }
    throw new APIClientError(response.status, detail);
  }
  return response;
}

// ==================== Header Parsing ====================

/**
 * Parse binary slice headers into typed metadata
 */
export function parseSliceHeaders(headers: Headers): ParsedSliceHeaders {
  const getHeader = (name: string): string => {
    const value = headers.get(name);
    if (!value) {
      throw new Error(`Missing required header: ${name}`);
    }
    return value;
  };

  // Shape: "rows,cols"
  const shapeStr = getHeader('x-volume-shape');
  const [rows, cols] = shapeStr.split(',').map(Number);

  // Dtype
  const dtype = getHeader('x-volume-dtype') as 'float32' | 'uint16' | 'int16';

  // Slice metadata
  const sliceIndex = Number(getHeader('x-slice-index'));
  const axis = getHeader('x-slice-axis') as 'axial' | 'coronal' | 'sagittal';
  const totalSlices = Number(getHeader('x-total-slices'));

  // Edge letters "left,right,top,bottom". Optional: without them no letters are shown.
  let orientation: SliceOrientation | undefined;
  const orientationParts = headers.get('x-slice-orientation')?.split(',').map((s) => s.trim());
  if (orientationParts?.length === 4 && orientationParts.every((s) => s.length > 0)) {
    const [left, right, top, bottom] = orientationParts;
    orientation = { left, right, top, bottom };
  }

  // Endianness (default to little if not specified)
  const endian = (headers.get('x-endian') as 'little' | 'big') || 'little';

  // Optional intensity range for debugging
  let intensityRange: [number, number] | undefined;
  const rangeStr = headers.get('x-intensity-range');
  if (rangeStr) {
    const [min, max] = rangeStr.split(',').map(Number);
    intensityRange = [min, max];
  }

  // Content length
  const contentLength = Number(getHeader('content-length'));

  return {
    shape: [rows, cols],
    orientation,
    dtype,
    sliceIndex,
    axis,
    totalSlices,
    endian,
    intensityRange,
    contentLength,
  };
}

/**
 * Convert ArrayBuffer to typed array based on dtype
 */
export function arrayBufferToTypedArray(
  buffer: ArrayBuffer,
  dtype: 'float32' | 'uint16' | 'int16'
): Float32Array | Uint16Array | Int16Array {
  switch (dtype) {
    case 'float32':
      return new Float32Array(buffer);
    case 'uint16':
      return new Uint16Array(buffer);
    case 'int16':
      return new Int16Array(buffer);
    default:
      throw new Error(`Unsupported dtype: ${dtype}`);
  }
}

// ==================== Slice Fetching ====================

/**
 * Fetch a single 2D slice as binary data
 *
 * Used for both MR and segmentation: each is fetched slice by slice, and the
 * server orients both the same way from their own affines.
 */
export async function fetchSlice(
  volumeId: string,
  index: number,
  axis: Axis = 'axial'
): Promise<SliceData> {
  const axisNum = AXIS_MAP[axis];
  const url = `/volumes/${volumeId}/slice?index=${index}&axis=${axisNum}`;

  const response = await fetchArrayBuffer(url);

  // Parse headers
  const metadata = parseSliceHeaders(response.headers);

  // Read binary data
  const buffer = await response.arrayBuffer();
  const data = arrayBufferToTypedArray(buffer, metadata.dtype);

  // Verify data size matches expected
  const expectedSize = metadata.shape[0] * metadata.shape[1];
  if (data.length !== expectedSize) {
    console.warn(
      `Slice data size mismatch: expected ${expectedSize}, got ${data.length}`
    );
  }

  return { data, metadata };
}

// ==================== Volume Metadata ====================

export async function fetchVolumeMetadata(volumeId: string): Promise<VolumeMetadata> {
  return fetchJson<VolumeMetadata>(`/volumes/${volumeId}/metadata`);
}

export async function fetchVolumeShape(volumeId: string): Promise<{
  volume_id: string;
  shape: [number, number, number];
  total_voxels: number;
  estimated_size_mb: number;
}> {
  return fetchJson(`/volumes/${volumeId}/shape`);
}

// ==================== Segmentation ====================

export async function fetchSegmentationColormap(
  segmentationId: string
): Promise<SegmentationColormapResponse> {
  return fetchJson<SegmentationColormapResponse>(
    `/segmentations/${segmentationId}/colormap`
  );
}

// ==================== Studies & Patients ====================

export async function fetchStudies(patientId?: string): Promise<StudyListResponse> {
  const url = patientId ? `/studies?patient_id=${patientId}` : '/studies';
  return fetchJson<StudyListResponse>(url);
}

export async function fetchPatients(
  limit: number = 100,
  offset: number = 0
): Promise<PatientListResponse> {
  return fetchJson<PatientListResponse>(`/patients?limit=${limit}&offset=${offset}`);
}

// ==================== Upload ====================

export async function uploadFiles(
  files: File[],
  patientId: string,
  patientName?: string,
  studyDescription?: string
): Promise<UploadResponse> {
  const formData = new FormData();

  files.forEach((file) => {
    formData.append('files', file);
  });
  formData.append('patient_id', patientId);
  if (patientName) formData.append('patient_name', patientName);
  if (studyDescription) formData.append('study_description', studyDescription);

  const response = await fetch(`${API_BASE}/upload`, {
    method: 'POST',
    body: formData,
  });

  return handleResponse<UploadResponse>(response);
}

// ==================== Delete ====================

export async function deleteStudy(studyId: string): Promise<{ status: string; study_id: string; deleted_files: number }> {
  const response = await fetch(`${API_BASE}/studies/${studyId}?delete_files=true`, {
    method: 'DELETE',
  });
  return handleResponse(response);
}

// ==================== Full Volume (Use Sparingly) ====================

/**
 * Fetch full volume as binary stream
 *
 * WARNING: This can exhaust browser memory. Only use for small volumes or when
 * absolutely necessary. Prefer slice-based loading.
 *
 * The voxels and the shape are in file storage order. Unlike fetchSlice, nothing
 * is reoriented for display, so do not draw slices cut from this array.
 */
export async function fetchFullVolume(
  volumeId: string,
  dtype: 'float32' | 'uint16' = 'float32'
): Promise<{
  data: Float32Array | Uint16Array | Int16Array;
  shape: [number, number, number];
}> {
  const url = `/volumes/${volumeId}/data?dtype=${dtype}`;
  const response = await fetchArrayBuffer(url);

  // Parse shape from headers
  const shapeStr = response.headers.get('x-volume-shape');
  if (!shapeStr) {
    throw new Error('Missing X-Volume-Shape header');
  }
  const shape = shapeStr.split(',').map(Number) as [number, number, number];

  // Read binary data
  const buffer = await response.arrayBuffer();
  const data = arrayBufferToTypedArray(buffer, dtype);

  return { data, shape };
}
