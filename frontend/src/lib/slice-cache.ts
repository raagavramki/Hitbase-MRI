/**
 * LRU Slice Cache
 *
 * Per Phase 4A improvement: In-memory LRU cache for slice data
 * to avoid refetch on scroll.
 *
 * Keeps raw slice data (not display-transformed) for up to 128 slices.
 */

import type { SliceData } from '@/types/api';

export interface SliceCacheKey {
  volumeId: string;
  axis: 'axial' | 'coronal' | 'sagittal';
  index: number;
}

export function createSliceCacheKey(key: SliceCacheKey): string {
  return `${key.volumeId}:${key.axis}:${key.index}`;
}

export class LRUSliceCache {
  private cache: Map<string, SliceData>;
  private maxSize: number;

  constructor(maxSize: number = 128) {
    this.cache = new Map();
    this.maxSize = maxSize;
  }

  get(key: SliceCacheKey): SliceData | undefined {
    const cacheKey = createSliceCacheKey(key);
    const value = this.cache.get(cacheKey);

    if (value) {
      // Move to end (most recently used)
      this.cache.delete(cacheKey);
      this.cache.set(cacheKey, value);
    }

    return value;
  }

  set(key: SliceCacheKey, value: SliceData): void {
    const cacheKey = createSliceCacheKey(key);

    // Remove if exists (to update position)
    if (this.cache.has(cacheKey)) {
      this.cache.delete(cacheKey);
    }

    // Add to end
    this.cache.set(cacheKey, value);

    // Evict oldest if over capacity
    if (this.cache.size > this.maxSize) {
      const firstKey = this.cache.keys().next().value;
      if (firstKey) {
        this.cache.delete(firstKey);
      }
    }
  }

  has(key: SliceCacheKey): boolean {
    return this.cache.has(createSliceCacheKey(key));
  }

  clear(): void {
    this.cache.clear();
  }

  getSize(): number {
    return this.cache.size;
  }

  /**
   * Estimate memory usage in MB
   * Assumes Float32Array (4 bytes per element)
   */
  getEstimatedMemoryUsage(): number {
    let totalBytes = 0;
    this.cache.forEach((slice) => {
      totalBytes += slice.data.byteLength;
    });
    return totalBytes / (1024 * 1024);
  }

  /**
   * Prefetch adjacent slices
   * Returns keys that should be fetched
   */
  getPrefetchKeys(
    volumeId: string,
    axis: 'axial' | 'coronal' | 'sagittal',
    currentIndex: number,
    totalSlices: number,
    prefetchRange: number = 2
  ): SliceCacheKey[] {
    const keys: SliceCacheKey[] = [];

    for (let offset = -prefetchRange; offset <= prefetchRange; offset++) {
      if (offset === 0) continue; // Skip current slice

      const index = currentIndex + offset;
      if (index < 0 || index >= totalSlices) continue;

      const key: SliceCacheKey = { volumeId, axis, index };
      if (!this.has(key)) {
        keys.push(key);
      }
    }

    return keys;
  }
}

// Singleton instance
export const sliceCache = new LRUSliceCache(128);
