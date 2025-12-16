/**
 * Patient API service - handles patient listing from GCS or local storage
 */

import { apiRequest } from './client';
import type { PatientsResponse } from '@/types/api.types';

/**
 * Fetch list of patients for a given dataset split
 * @param split - 'training' or 'validation'
 * @returns Array of patient IDs
 */
export async function fetchPatients(split: 'training' | 'validation'): Promise<string[]> {
  try {
    const data = await apiRequest<string[] | PatientsResponse>({
      method: 'GET',
      url: '/api/patients',
      params: { split },
    });

    // Handle both array response and object response formats
    if (Array.isArray(data)) {
      return data;
    } else if (data && typeof data === 'object' && 'patients' in data) {
      return data.patients || [];
    }

    return [];
  } catch (error) {
    console.error('Failed to fetch patients:', error);
    throw error;
  }
}
