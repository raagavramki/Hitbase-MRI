/**
 * Conversion API service - handles NIfTI to DICOM conversion and Orthanc upload
 * This is critical for maintaining stable connection to Orthanc database
 */

import { apiRequest } from './client';
import type { StudyRequest, StudyResponse } from '@/types/api.types';

/**
 * Request DICOM conversion and upload to Orthanc
 * This triggers the full pipeline:
 * 1. Download from GCS (if needed)
 * 2. Convert NIfTI to DICOM
 * 3. Upload to Orthanc PACS
 * 4. Return OHIF viewer URL
 *
 * @param patientId - BraTS patient ID
 * @param split - Dataset split ('training' or 'validation')
 * @returns Study response with Orthanc study UID and OHIF URL
 */
export async function requestStudyConversion(
  patientId: string,
  split: 'training' | 'validation' = 'training'
): Promise<StudyResponse> {
  try {
    const requestBody: StudyRequest = {
      patient_id: patientId,
      split,
    };

    const response = await apiRequest<StudyResponse>({
      method: 'POST',
      url: '/api/request-study',
      data: requestBody,
    });

    return response;
  } catch (error) {
    console.error('Failed to convert study:', error);
    throw error;
  }
}
