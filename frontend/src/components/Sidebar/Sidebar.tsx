import type { Split } from '@/types/common.types';
import './Sidebar.css';

interface SidebarProps {
  split: Split;
  onSplitChange: (split: Split) => void;
}

export function Sidebar({ split, onSplitChange }: SidebarProps) {
  return (
    <aside className="sidebar">
      <div className="brand-block">
        <div className="brand-logo-wide">
          <img src="/logo.jpg" alt="Hitbase MRI" />
        </div>
      </div>

      <div>
        <div className="sidebar-section-title">Pipeline</div>
        <div className="sidebar-card">
          <h3>BraTS Tumor Workflow</h3>
          <p>Convert NIfTI volumes into DICOM series, push to Orthanc, and launch OHIF for interactive review.</p>
          <div className="flow-pill">
            <div className="flow-pill-row">
              <span className="flow-arrow">●</span> Select <strong>BraTS Patient</strong>
            </div>
            <div className="flow-pill-row">
              <span className="flow-arrow">➜</span> NIfTI ➝ DICOM ➝ Orthanc
            </div>
            <div className="flow-pill-row">
              <span className="flow-arrow">➜</span> Open study in <strong>OHIF</strong> with segmentation overlay
            </div>
          </div>
        </div>
      </div>

      <div>
        <div className="sidebar-section-title">Dataset Split</div>
        <div className="toggle-row">
          <button
            className={`toggle-btn ${split === 'training' ? 'active' : ''}`}
            onClick={() => onSplitChange('training')}
          >
            Training
          </button>
          <button
            className={`toggle-btn ${split === 'validation' ? 'active' : ''}`}
            onClick={() => onSplitChange('validation')}
          >
            Validation
          </button>
        </div>
        <div className="hint">Switching datasets queries GCS.</div>
      </div>
    </aside>
  );
}
