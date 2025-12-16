/**
 * Cache API service - handles DICOM cache management
 */

import { apiRequest } from './client';
import type { CacheStatus } from '@/types/api.types';

/**
 * Get cache status for a specific patient
 * @param patientId - BraTS patient ID
 * @returns Cache status including DICOM file list
 */
export async function getCacheStatus(patientId: string): Promise<CacheStatus> {
  try {
    const response = await apiRequest<CacheStatus>({
      method: 'GET',
      url: `/api/cache/${patientId}`,
    });

    return response;
  } catch (error) {
    console.error('Failed to get cache status:', error);
    throw error;
  }
}

/**
 * Clear cached DICOM files for a patient
 * @param patientId - BraTS patient ID
 * @returns Success status
 */
export async function clearCache(patientId: string): Promise<{ success: boolean; message: string }> {
  try {
    const response = await apiRequest<{ success: boolean; message: string }>({
      method: 'DELETE',
      url: `/api/cache/${patientId}`,
    });

    return response;
  } catch (error) {
    console.error('Failed to clear cache:', error);
    throw error;
  }
}
