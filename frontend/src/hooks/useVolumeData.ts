/**
 * Volume Metadata Hooks
 *
 * Fetch volume metadata, shape, and segmentation colormap
 */

import { useQuery } from '@tanstack/react-query';
import {
  fetchVolumeMetadata,
  fetchVolumeShape,
  fetchSegmentationColormap,
} from '@/lib/api-client';

/**
 * Fetch volume metadata
 */
export function useVolumeMetadata(volumeId: string | null, enabled: boolean = true) {
  return useQuery({
    queryKey: ['volume-metadata', volumeId],
    queryFn: () => {
      if (!volumeId) throw new Error('Volume ID is required');
      return fetchVolumeMetadata(volumeId);
    },
    enabled: enabled && volumeId !== null,
    staleTime: 10 * 60 * 1000, // 10 minutes
    gcTime: 30 * 60 * 1000, // 30 minutes
  });
}

/**
 * Fetch volume shape (quick check without loading data)
 */
export function useVolumeShape(volumeId: string | null, enabled: boolean = true) {
  return useQuery({
    queryKey: ['volume-shape', volumeId],
    queryFn: () => {
      if (!volumeId) throw new Error('Volume ID is required');
      return fetchVolumeShape(volumeId);
    },
    enabled: enabled && volumeId !== null,
    staleTime: 10 * 60 * 1000,
  });
}

/**
 * Fetch segmentation colormap
 */
export function useSegmentationColormap(
  segmentationId: string | null,
  enabled: boolean = true
) {
  return useQuery({
    queryKey: ['segmentation-colormap', segmentationId],
    queryFn: () => {
      if (!segmentationId) throw new Error('Segmentation ID is required');
      return fetchSegmentationColormap(segmentationId);
    },
    enabled: enabled && segmentationId !== null,
    staleTime: 15 * 60 * 1000, // 15 minutes (colormaps rarely change)
  });
}
