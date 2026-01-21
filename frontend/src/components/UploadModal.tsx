import { useState, useRef } from 'react';
import { useUploadFiles } from '../hooks/useStudyList';

interface UploadModalProps {
  onClose: () => void;
}

/**
 * UploadModal Component
 *
 * Modal for uploading NIfTI files to create a new study.
 */
export default function UploadModal({ onClose }: UploadModalProps) {
  const [files, setFiles] = useState<File[]>([]);
  const [patientId, setPatientId] = useState('');
  const [patientName, setPatientName] = useState('');
  const [studyDescription, setStudyDescription] = useState('');
  const fileInputRef = useRef<HTMLInputElement>(null);

  const uploadMutation = useUploadFiles();

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      setFiles(Array.from(e.target.files));
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (e.dataTransfer.files) {
      setFiles(Array.from(e.dataTransfer.files));
    }
  };

  const handleUpload = async () => {
    if (files.length === 0 || !patientId.trim()) {
      alert('Please select files and enter a patient ID');
      return;
    }

    try {
      await uploadMutation.mutateAsync({
        files,
        patientId: patientId.trim(),
        patientName: patientName.trim() || undefined,
        studyDescription: studyDescription.trim() || undefined,
      });

      alert('Upload successful!');
      onClose();
    } catch (error) {
      console.error('Upload failed:', error);
      alert('Upload failed. Check console for details.');
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm">
      <div className="w-full max-w-2xl rounded-lg border border-clinical-border bg-clinical-navy shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-clinical-border p-6">
          <h2 className="text-xl font-semibold">Upload NIfTI Files</h2>
          <button
            onClick={onClose}
            className="text-clinical-text-dim hover:text-clinical-text transition"
          >
            ✕
          </button>
        </div>

        {/* Content */}
        <div className="p-6 space-y-6">
          {/* File Drop Zone */}
          <div
            onDrop={handleDrop}
            onDragOver={(e) => e.preventDefault()}
            onClick={() => fileInputRef.current?.click()}
            className="cursor-pointer rounded-lg border-2 border-dashed border-clinical-border bg-clinical-darkest p-8 text-center transition hover:border-clinical-accent/50"
          >
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".nii,.nii.gz"
              onChange={handleFileSelect}
              className="hidden"
            />
            {files.length === 0 ? (
              <>
                <div className="text-clinical-text-dim text-lg mb-2">
                  Drop NIfTI files here or click to browse
                </div>
                <div className="mono text-clinical-text-dim text-xs">
                  Accepts .nii and .nii.gz files
                </div>
              </>
            ) : (
              <div>
                <div className="text-clinical-text mb-2 font-semibold">
                  {files.length} file{files.length > 1 ? 's' : ''} selected
                </div>
                <div className="mono text-clinical-text-dim text-xs space-y-1">
                  {files.map((file, idx) => (
                    <div key={idx}>{file.name}</div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Form Fields */}
          <div className="space-y-4">
            <div>
              <label className="mb-2 block text-sm font-medium">
                Patient ID <span className="text-red-400">*</span>
              </label>
              <input
                type="text"
                value={patientId}
                onChange={(e) => setPatientId(e.target.value)}
                placeholder="e.g., BraTS-001"
                className="mono w-full rounded border border-clinical-border bg-clinical-darkest px-4 py-2 text-sm focus:border-clinical-accent focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium">
                Patient Name (Optional)
              </label>
              <input
                type="text"
                value={patientName}
                onChange={(e) => setPatientName(e.target.value)}
                placeholder="e.g., John Doe"
                className="w-full rounded border border-clinical-border bg-clinical-darkest px-4 py-2 text-sm focus:border-clinical-accent focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium">
                Study Description (Optional)
              </label>
              <input
                type="text"
                value={studyDescription}
                onChange={(e) => setStudyDescription(e.target.value)}
                placeholder="e.g., Brain MRI with tumor segmentation"
                className="w-full rounded border border-clinical-border bg-clinical-darkest px-4 py-2 text-sm focus:border-clinical-accent focus:outline-none"
              />
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-3 border-t border-clinical-border p-6">
          <button
            onClick={onClose}
            className="rounded border border-clinical-border px-4 py-2 text-sm font-medium transition hover:bg-clinical-blue"
          >
            Cancel
          </button>
          <button
            onClick={handleUpload}
            disabled={files.length === 0 || !patientId.trim() || uploadMutation.isPending}
            className="rounded bg-clinical-accent px-4 py-2 text-sm font-medium transition hover:bg-clinical-blue disabled:opacity-30 disabled:cursor-not-allowed"
          >
            {uploadMutation.isPending ? 'Uploading...' : 'Upload'}
          </button>
        </div>
      </div>
    </div>
  );
}
