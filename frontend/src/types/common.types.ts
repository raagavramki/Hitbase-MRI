/**
 * Common types used throughout the application
 */

export type Split = 'training' | 'validation';

export type ConversionStatus = 'idle' | 'in_progress' | 'completed' | 'error';

export interface Patient {
  id: string;
  origin: string;
  status: 'ready' | 'cached' | 'converting';
}

export interface ConversionProgress {
  patientId: string;
  status: ConversionStatus;
  progress: number;
  message?: string;
  startedAt?: number;
  completedAt?: number;
  studyUid?: string;
  ohifUrl?: string;
  error?: string;
}

export interface ActivityLogEntry {
  timestamp: Date;
  message: string;
  level: 'success' | 'error' | 'info';
}
