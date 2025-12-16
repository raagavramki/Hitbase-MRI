/**
 * Axios API client configured for stable communication with FastAPI backend
 * Ensures reliable connection to Orthanc PACS system
 */

import axios, { AxiosError, AxiosRequestConfig, AxiosResponse } from 'axios';
import type { ApiError } from '@/types/api.types';

// Get base URL from environment or use relative path in production
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '';

/**
 * Axios instance configured for the BraTS API
 * - 120s timeout for long-running DICOM conversions
 * - Automatic error handling
 * - Request/response logging in development
 */
export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000, // 2 minutes for DICOM conversion operations
  headers: {
    'Content-Type': 'application/json',
  },
});

/**
 * Request interceptor: Log API calls in development
 */
apiClient.interceptors.request.use(
  (config) => {
    if (import.meta.env.DEV) {
      console.log(`[API Request] ${config.method?.toUpperCase()} ${config.url}`, config.data);
    }
    return config;
  },
  (error) => {
    console.error('[API Request Error]', error);
    return Promise.reject(error);
  }
);

/**
 * Response interceptor: Handle errors globally
 */
apiClient.interceptors.response.use(
  (response: AxiosResponse) => {
    if (import.meta.env.DEV) {
      console.log(`[API Response] ${response.config.url}`, response.data);
    }
    return response;
  },
  (error: AxiosError<ApiError>) => {
    const message = error.response?.data?.detail || error.message || 'Unknown error occurred';
    const status = error.response?.status;

    // Log all errors for debugging
    console.error('[API Error]', {
      url: error.config?.url,
      method: error.config?.method,
      status,
      message,
      data: error.response?.data,
    });

    // Add user-friendly message to error
    const enhancedError = new Error(message) as AxiosError<ApiError>;
    enhancedError.response = error.response;
    enhancedError.config = error.config;

    return Promise.reject(enhancedError);
  }
);

/**
 * Type-safe API request wrapper
 */
export async function apiRequest<T>(config: AxiosRequestConfig): Promise<T> {
  const response = await apiClient.request<T>(config);
  return response.data;
}
