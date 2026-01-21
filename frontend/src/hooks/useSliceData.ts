/**
 * useSliceData Hook
 *
 * Fetches and caches 2D slice data with:
 * - TanStack Query for server state
 * - LRU cache for in-memory optimization
 * - Automatic prefetching of adjacent slices
 *
 * Per Phase 4A improvements:
 * - Query key does NOT include WL (display transform only)
 * - Raw slice cached separately from display
 * - Prefetch ±2 slices for smooth scrolling
 */

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';
import { fetchSlice } from '@/lib/api-client';
import { sliceCache, type SliceCacheKey } from '@/lib/slice-cache';
import type { Axis, SliceData } from '@/types/api';

export interface UseSliceDataOptions {
  volumeId: string | null;
  index: number;
  axis: Axis;
  enabled?: boolean;
  prefetchRange?: number; // Number of slices to prefetch (default: 2)
}

/**
 * Fetch slice data with caching and prefetching
 */
export function useSliceData(options: UseSliceDataOptions) {
  const { volumeId, index, axis, enabled = true, prefetchRange = 2 } = options;
  const queryClient = useQueryClient();

  // Query key: volumeId, axis, index (no WL!)
  const queryKey = ['slice', volumeId, axis, index] as const;

  const query = useQuery({
    queryKey,
    queryFn: async (): Promise<SliceData> => {
      if (!volumeId) {
        throw new Error('Volume ID is required');
      }

      // Check LRU cache first
      const cacheKey: SliceCacheKey = { volumeId, axis, index };
      const cached = sliceCache.get(cacheKey);
      if (cached) {
        return cached;
      }

      // Fetch from server
      const sliceData = await fetchSlice(volumeId, index, axis);

      // Store in LRU cache
      sliceCache.set(cacheKey, sliceData);

      return sliceData;
    },
    enabled: enabled && volumeId !== null,
    staleTime: 5 * 60 * 1000, // 5 minutes
    gcTime: 10 * 60 * 1000, // 10 minutes (formerly cacheTime)
    retry: 2,
  });

  // Prefetch adjacent slices
  useEffect(() => {
    if (!volumeId || !query.data) return;

    const totalSlices = query.data.metadata.totalSlices;

    // Get keys to prefetch
    const prefetchKeys = sliceCache.getPrefetchKeys(
      volumeId,
      axis,
      index,
      totalSlices,
      prefetchRange
    );

    // Prefetch in background
    prefetchKeys.forEach((key) => {
      const prefetchQueryKey = ['slice', key.volumeId, key.axis, key.index];

      queryClient.prefetchQuery({
        queryKey: prefetchQueryKey,
        queryFn: async () => {
          const sliceData = await fetchSlice(key.volumeId, key.index, key.axis);
          sliceCache.set(key, sliceData);
          return sliceData;
        },
        staleTime: 5 * 60 * 1000,
      });
    });
  }, [volumeId, index, axis, query.data, queryClient, prefetchRange]);

  return query;
}

/**
 * Get cache statistics for debugging
 */
export function useSliceCacheStats() {
  return {
    size: sliceCache.getSize(),
    memoryUsageMB: sliceCache.getEstimatedMemoryUsage(),
  };
}
