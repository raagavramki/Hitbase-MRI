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
  const [uploadMode, setUploadMode] = useState<'files' | 'folder'>('folder');
  const fileInputRef = useRef<HTMLInputElement>(null);
  const folderInputRef = useRef<HTMLInputElement>(null);

  const uploadMutation = useUploadFiles();

  /**
   * Extract patient ID from file path or filename.
   * Tries to detect BraTS-style folder names or use common parent folder.
   */
  const extractPatientIdFromFiles = (fileList: File[]): string | null => {
    if (fileList.length === 0) return null;

    const firstFile = fileList[0];

    // First, try to extract from webkitRelativePath (folder upload)
    // Path format: "FolderName/subfolder/file.nii.gz" or "FolderName/file.nii.gz"
    const relativePath = (firstFile as any).webkitRelativePath;
    if (relativePath) {
      const pathParts = relativePath.split('/');
      if (pathParts.length > 0) {
        // Use the root folder name as patient ID
        const folderName = pathParts[0];
        if (folderName && folderName.length > 0) {
          return folderName;
        }
      }
    }

    // Check for BraTS-style pattern in filename (e.g., BraTS-GLI-00005-100-t1c.nii.gz)
    const bratsMatch = firstFile.name.match(/^(BraTS[A-Za-z0-9-]+?)[-_](?:t1n|t1c|t2w|t2f|seg)/i);
    if (bratsMatch) {
      return bratsMatch[1];
    }

    // Try to find common prefix from all files (folder name style)
    // e.g., if files are: subject001-t1c.nii.gz, subject001-t2w.nii.gz
    // extract "subject001"
    const basenames = fileList.map((f) => f.name.replace(/\.nii(\.gz)?$/i, ''));
    if (basenames.length > 0) {
      // Find longest common prefix
      const firstBase = basenames[0];
      let prefixEnd = firstBase.length;

      for (const base of basenames) {
        let i = 0;
        while (i < prefixEnd && i < base.length && firstBase[i] === base[i]) {
          i++;
        }
        prefixEnd = i;
      }

      // Look for separator before modality suffix
      const prefix = firstBase.substring(0, prefixEnd);
      const cleanPrefix = prefix.replace(/[-_]+$/, ''); // Remove trailing separators

      if (cleanPrefix.length > 2) {
        return cleanPrefix;
      }
    }

    return null;
  };

  /**
   * Detect modality type from filename
   */
  const detectModalityFromFilename = (filename: string): string | null => {
    const lower = filename.toLowerCase();
    if (lower.includes('t1c') || lower.includes('t1ce') || lower.includes('t1-ce') || lower.includes('_ce')) return 't1c';
    if (lower.includes('t1n') || lower.includes('t1') && !lower.includes('t1c')) return 't1n';
    if (lower.includes('t2f') || lower.includes('flair') || lower.includes('t2-flair')) return 't2f';
    if (lower.includes('t2w') || lower.includes('t2') && !lower.includes('t2f')) return 't2w';
    if (lower.includes('seg') || lower.includes('mask') || lower.includes('label')) return 'seg';
    return null;
  };

  /**
   * Get modality display name
   */
  const getModalityDisplay = (modality: string | null): string => {
    const displayMap: Record<string, string> = {
      t1n: 'T1',
      t1c: 'T1c (Contrast)',
      t2w: 'T2',
      t2f: 'T2-FLAIR',
      seg: 'Segmentation',
    };
    return modality ? displayMap[modality] || modality.toUpperCase() : 'Unknown';
  };

  /**
   * Filter for NIfTI files only
   */
  const filterNiftiFiles = (fileList: File[]): File[] => {
    return fileList.filter((f) =>
      f.name.toLowerCase().endsWith('.nii') ||
      f.name.toLowerCase().endsWith('.nii.gz')
    );
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      const allFiles = Array.from(e.target.files);
      const niftiFiles = filterNiftiFiles(allFiles);
      setFiles(niftiFiles);

      // Auto-detect patient ID if not already set
      if (!patientId.trim()) {
        const detected = extractPatientIdFromFiles(niftiFiles);
        if (detected) {
          setPatientId(detected);
          // Also set patient name to the same for convenience
          if (!patientName.trim()) {
            setPatientName(detected);
          }
        }
      }
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();

    // Handle both files and folders from drag-drop
    const items = e.dataTransfer.items;
    const filePromises: Promise<File[]>[] = [];

    if (items) {
      for (let i = 0; i < items.length; i++) {
        const item = items[i].webkitGetAsEntry?.();
        if (item) {
          filePromises.push(traverseFileTree(item));
        }
      }

      Promise.all(filePromises).then((results) => {
        const allFiles = results.flat();
        const niftiFiles = filterNiftiFiles(allFiles);
        setFiles(niftiFiles);

        if (!patientId.trim()) {
          const detected = extractPatientIdFromFiles(niftiFiles);
          if (detected) {
            setPatientId(detected);
            if (!patientName.trim()) {
              setPatientName(detected);
            }
          }
        }
      });
    } else if (e.dataTransfer.files) {
      const fileList = filterNiftiFiles(Array.from(e.dataTransfer.files));
      setFiles(fileList);

      if (!patientId.trim()) {
        const detected = extractPatientIdFromFiles(fileList);
        if (detected) {
          setPatientId(detected);
          if (!patientName.trim()) {
            setPatientName(detected);
          }
        }
      }
    }
  };

  /**
   * Recursively traverse file tree for folder drops
   */
  const traverseFileTree = (item: any, path = ''): Promise<File[]> => {
    return new Promise((resolve) => {
      if (item.isFile) {
        item.file((file: File) => {
          // Create a new file with the relative path stored
          Object.defineProperty(file, 'webkitRelativePath', {
            value: path + file.name,
            writable: false,
          });
          resolve([file]);
        });
      } else if (item.isDirectory) {
        const dirReader = item.createReader();
        const entries: any[] = [];

        const readEntries = () => {
          dirReader.readEntries((results: any[]) => {
            if (results.length) {
              entries.push(...results);
              readEntries();
            } else {
              Promise.all(
                entries.map((entry) =>
                  traverseFileTree(entry, path + item.name + '/')
                )
              ).then((files) => resolve(files.flat()));
            }
          });
        };

        readEntries();
      }
    });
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
      const reason = error instanceof Error ? error.message : 'Check console for details.';
      alert(`Upload failed: ${reason}`);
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
          {/* Upload Mode Toggle */}
          <div className="flex gap-2">
            <button
              onClick={() => setUploadMode('folder')}
              className={`flex-1 rounded px-3 py-2 text-sm font-medium transition ${
                uploadMode === 'folder'
                  ? 'bg-clinical-accent text-white'
                  : 'bg-clinical-darkest text-clinical-text-dim hover:bg-clinical-blue/30'
              }`}
            >
              Upload Folder
            </button>
            <button
              onClick={() => setUploadMode('files')}
              className={`flex-1 rounded px-3 py-2 text-sm font-medium transition ${
                uploadMode === 'files'
                  ? 'bg-clinical-accent text-white'
                  : 'bg-clinical-darkest text-clinical-text-dim hover:bg-clinical-blue/30'
              }`}
            >
              Upload Files
            </button>
          </div>

          {/* File/Folder Drop Zone */}
          <div
            onDrop={handleDrop}
            onDragOver={(e) => e.preventDefault()}
            onClick={() =>
              uploadMode === 'folder'
                ? folderInputRef.current?.click()
                : fileInputRef.current?.click()
            }
            className="cursor-pointer rounded-lg border-2 border-dashed border-clinical-border bg-clinical-darkest p-8 text-center transition hover:border-clinical-accent/50"
          >
            {/* Hidden file input */}
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".nii,.nii.gz"
              onChange={handleFileSelect}
              className="hidden"
            />
            {/* Hidden folder input */}
            <input
              ref={folderInputRef}
              type="file"
              // @ts-expect-error - webkitdirectory is a non-standard attribute
              webkitdirectory=""
              multiple
              onChange={handleFileSelect}
              className="hidden"
            />
            {files.length === 0 ? (
              <>
                <div className="text-clinical-text-dim text-lg mb-2">
                  {uploadMode === 'folder'
                    ? 'Drop a folder here or click to browse'
                    : 'Drop NIfTI files here or click to browse'}
                </div>
                <div className="mono text-clinical-text-dim text-xs">
                  {uploadMode === 'folder'
                    ? 'Select a folder containing .nii/.nii.gz files (4 modalities + optional segmentation)'
                    : 'Accepts .nii and .nii.gz files'}
                </div>
              </>
            ) : (
              <div>
                <div className="text-clinical-text mb-3 font-semibold">
                  {files.length} NIfTI file{files.length > 1 ? 's' : ''} found
                </div>
                <div className="mono text-xs space-y-1.5 max-h-40 overflow-y-auto">
                  {files.map((file, idx) => {
                    const modality = detectModalityFromFilename(file.name);
                    return (
                      <div
                        key={idx}
                        className="flex items-center justify-between px-2 py-1 rounded bg-clinical-blue/20"
                      >
                        <span className="text-clinical-text-dim truncate flex-1 mr-2">
                          {file.name}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded text-xs font-medium ${
                            modality === 'seg'
                              ? 'bg-green-500/20 text-green-400'
                              : modality
                              ? 'bg-clinical-accent/20 text-clinical-accent'
                              : 'bg-yellow-500/20 text-yellow-400'
                          }`}
                        >
                          {getModalityDisplay(modality)}
                        </span>
                      </div>
                    );
                  })}
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    setFiles([]);
                    setPatientId('');
                    setPatientName('');
                  }}
                  className="mt-3 text-xs text-clinical-text-dim hover:text-red-400 transition"
                >
                  Clear selection
                </button>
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
