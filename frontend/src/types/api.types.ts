/**
 * TypeScript types matching FastAPI Pydantic models
 * These types ensure type-safe communication with the backend API
 * and maintain compatibility with Orthanc PACS integration
 */

// Request body for triggering a conversion
export interface StudyRequest {
  patient_id: string;
  split?: 'train' | 'val' | 'training' | 'validation';
}

// Response sent to frontend after study conversion
export interface StudyResponse {
  success: boolean;
  message: string;
  patient_id: string;
  study_instance_uid?: string;
  study_uid?: string; // Alternate field name
  ohif_url?: string;
  orthanc_url?: string; // Alternate field name
  cached?: boolean;
  cache_status?: {
    cached: boolean;
    cache_path?: string;
    dicom_files?: string[];
  };
}

// Cache status for a patient
export interface CacheStatus {
  patient_id: string;
  cached: boolean;
  cache_path?: string;
  dicom_files?: string[];
  created_at?: string;
}

// Health check response
export interface HealthStatus {
  status: string;
  orthanc_connected: boolean;
  gcs_available?: boolean;
  cache_dir: string;
  timestamp: string;
}

// API error response
export interface ApiError {
  detail: string;
}

// Patients list response
export interface PatientsResponse {
  patients?: string[];
  count?: number;
}
