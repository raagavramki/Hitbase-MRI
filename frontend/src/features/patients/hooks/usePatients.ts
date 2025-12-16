import { useState, useEffect } from 'react';
import { fetchPatients } from '@services/api/patients.api';
import type { Split } from '@/types/common.types';

export function usePatients(split: Split) {
  const [patients, setPatients] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;

    async function loadPatients() {
      try {
        setLoading(true);
        setError(null);
        const data = await fetchPatients(split);

        if (mounted) {
          setPatients(data);
        }
      } catch (err) {
        if (mounted) {
          setError(err instanceof Error ? err.message : 'Failed to load patients');
        }
      } finally {
        if (mounted) {
          setLoading(false);
        }
      }
    }

    loadPatients();

    return () => {
      mounted = false;
    };
  }, [split]);

  return { patients, loading, error };
}
