import { useEffect, useCallback } from 'react';
import { useViewerStore } from '../store/viewer-store';

/**
 * KeyboardShortcuts Component
 *
 * Global keyboard shortcut handler for viewer interactions.
 * Mounted at app level to capture all key events.
 *
 * Shortcuts:
 * - ArrowUp/W: Next slice
 * - ArrowDown/S: Previous slice
 * - Space: Toggle segmentation overlay
 * - R: Reset window/level
 * - 1-4: Toggle individual segments (1=NETC, 2=SNFH, 3=ET, 4=RC)
 * - +/=: Zoom in
 * - -: Zoom out
 * - 0: Reset zoom
 */
export default function KeyboardShortcuts() {
  const {
    nextSlice,
    prevSlice,
    toggleSegmentation,
    resetWindowLevel,
    toggleSegment,
    zoom,
    setZoom,
    resetZoom,
    resetViewport,
  } = useViewerStore();

  const handleKeyDown = useCallback(
    (e: KeyboardEvent) => {
      // Ignore if user is typing in an input
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement
      ) {
        return;
      }

      switch (e.key.toLowerCase()) {
        // Slice navigation
        case 'arrowup':
        case 'w':
          e.preventDefault();
          nextSlice();
          break;

        case 'arrowdown':
        case 's':
          e.preventDefault();
          prevSlice();
          break;

        // Segmentation toggle
        case ' ':
          e.preventDefault();
          toggleSegmentation();
          break;

        // Reset window/level
        case 'r':
          e.preventDefault();
          resetWindowLevel();
          break;

        // Toggle individual segments
        case '1':
          e.preventDefault();
          toggleSegment(1); // NETC
          break;

        case '2':
          e.preventDefault();
          toggleSegment(2); // SNFH
          break;

        case '3':
          e.preventDefault();
          toggleSegment(3); // ET
          break;

        case '4':
          e.preventDefault();
          toggleSegment(4); // RC
          break;

        // Zoom controls
        case '+':
        case '=':
          e.preventDefault();
          setZoom(Math.min(5, zoom + 0.2));
          break;

        case '-':
          e.preventDefault();
          setZoom(Math.max(0.5, zoom - 0.2));
          break;

        case '0':
          e.preventDefault();
          resetZoom();
          break;

        // Reset viewport (zoom + pan)
        case 'escape':
          e.preventDefault();
          resetViewport();
          break;

        default:
          // No action for other keys
          break;
      }
    },
    [
      nextSlice,
      prevSlice,
      toggleSegmentation,
      resetWindowLevel,
      toggleSegment,
      zoom,
      setZoom,
      resetZoom,
      resetViewport,
    ]
  );

  useEffect(() => {
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [handleKeyDown]);

  // This component doesn't render anything
  return null;
}
