/**
 * Health API service - checks backend and Orthanc connectivity
 */

import { apiRequest } from './client';
import type { HealthStatus } from '@/types/api.types';

/**
 * Check health status of the API and Orthanc connection
 * @returns Health status including Orthanc connectivity
 */
export async function checkHealth(): Promise<HealthStatus> {
  try {
    const response = await apiRequest<HealthStatus>({
      method: 'GET',
      url: '/health',
    });

    return response;
  } catch (error) {
    console.error('Health check failed:', error);
    throw error;
  }
}
