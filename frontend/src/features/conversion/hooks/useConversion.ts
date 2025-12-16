import { useState } from 'react';
import { requestStudyConversion } from '@services/api/conversion.api';
import type { Split } from '@/types/common.types';
import type { StudyResponse } from '@/types/api.types';
import toast from 'react-hot-toast';

export function useConversion() {
  const [converting, setConverting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const convertStudy = async (patientId: string, split: Split): Promise<StudyResponse | null> => {
    try {
      setConverting(true);
      setError(null);

      toast.loading(`Converting ${patientId}...`, { id: patientId });

      const response = await requestStudyConversion(patientId, split);

      toast.success(response.message || 'Conversion completed', { id: patientId });

      // Open OHIF in new tab
      if (response.ohif_url) {
        setTimeout(() => {
          window.open(response.ohif_url, '_blank');
        }, 600);
      }

      return response;
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Conversion failed';
      setError(message);
      toast.error(message, { id: patientId });
      return null;
    } finally {
      setConverting(false);
    }
  };

  return { convertStudy, converting, error };
}
