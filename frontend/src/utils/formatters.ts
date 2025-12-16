/**
 * Utility functions for formatting data
 */

/**
 * Format timestamp for display
 */
export function formatTimestamp(dt: Date | number | null | undefined): string {
  if (!dt) return '—';

  const date = typeof dt === 'number' ? new Date(dt) : dt;

  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

/**
 * Format time for activity log
 */
export function formatTime(dt: Date | number): string {
  const date = typeof dt === 'number' ? new Date(dt) : dt;

  return date.toLocaleTimeString(undefined, {
    hour12: false,
    hour: '2-digit',
    minute: '2-digit',
  });
}
