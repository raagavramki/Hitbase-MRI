/**
 * Study List Hook
 *
 * Fetch and manage study/patient lists
 */

import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { fetchStudies, fetchPatients, uploadFiles, deleteStudy } from '@/lib/api-client';

/**
 * Fetch studies (optionally filtered by patient)
 */
export function useStudyList(patientId?: string) {
  return useQuery({
    queryKey: ['studies', patientId],
    queryFn: () => fetchStudies(patientId),
    staleTime: 2 * 60 * 1000, // 2 minutes
    gcTime: 10 * 60 * 1000,
  });
}

/**
 * Fetch patient list
 */
export function usePatientList(limit: number = 100, offset: number = 0) {
  return useQuery({
    queryKey: ['patients', limit, offset],
    queryFn: () => fetchPatients(limit, offset),
    staleTime: 5 * 60 * 1000, // 5 minutes
  });
}

/**
 * Upload files mutation
 */
export function useUploadFiles() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      files,
      patientId,
      patientName,
      studyDescription,
    }: {
      files: File[];
      patientId: string;
      patientName?: string;
      studyDescription?: string;
    }) => uploadFiles(files, patientId, patientName, studyDescription),
    onSuccess: () => {
      // Invalidate studies and patients to refetch
      queryClient.invalidateQueries({ queryKey: ['studies'] });
      queryClient.invalidateQueries({ queryKey: ['patients'] });
    },
  });
}

/**
 * Delete study mutation
 */
export function useDeleteStudy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (studyId: string) => deleteStudy(studyId),
    onSuccess: () => {
      // Invalidate studies and patients to refetch
      queryClient.invalidateQueries({ queryKey: ['studies'] });
      queryClient.invalidateQueries({ queryKey: ['patients'] });
    },
  });
}
