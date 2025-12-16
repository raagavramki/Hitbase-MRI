import { Button } from '../common/Button';
import { Spinner } from '../common/Spinner';
import './StudyPanel.css';

interface StudyPanelProps {
  selectedPatientId: string | null;
  onConvert: () => void;
  onRefresh: () => void;
  converting: boolean;
}

export function StudyPanel({ selectedPatientId, onConvert, onRefresh, converting }: StudyPanelProps) {
  return (
    <section className="panel">
      <div className="panel-header">
        <div>
          <div className="panel-header-title">Study & Conversion</div>
          <div className="panel-header-sub">
            {selectedPatientId ? `Selected: ${selectedPatientId}` : 'No patient selected yet.'}
          </div>
        </div>
      </div>

      <div className="detail-body">
        <div className="detail-section">
          <div className="detail-section-header">
            <div className="detail-section-title">Selection</div>
            <span className="pill">
              <span className={`pill-dot ${selectedPatientId ? 'green' : 'gray'}`}></span>
              <span>{selectedPatientId ? 'Patient selected' : 'Idle'}</span>
            </span>
          </div>
          <div className="kv-row">
            <div className="kv-label">Patient ID</div>
            <div className="kv-value accent">{selectedPatientId || '—'}</div>
          </div>
        </div>

        <div className="detail-section">
          <div className="detail-section-header">
            <div className="detail-section-title">Conversion Path</div>
          </div>
          <div className="conversion-flow">
            <div className="conversion-node">
              <span className="dot"></span>
              <span>
                NIfTI volume
                <br />
                <small>(BraTS)</small>
              </span>
            </div>
            <span className="conversion-arrow">➜</span>
            <div className="conversion-node">
              <span className="dot"></span>
              <span>
                DICOM series
                <br />
                <small>(per modality)</small>
              </span>
            </div>
            <span className="conversion-arrow">➜</span>
            <div className="conversion-node">
              <span className="dot"></span>
              <span>
                Orthanc
                <br />
                <small>DICOM Store</small>
              </span>
            </div>
            <span className="conversion-arrow">➜</span>
            <div className="conversion-node">
              <span className="dot"></span>
              <span>
                OHIF Viewer
                <br />
                <small>Segmentation overlay</small>
              </span>
            </div>
          </div>
          <div className="buttons-row">
            <Button
              variant="primary"
              onClick={onConvert}
              disabled={!selectedPatientId || converting}
              icon={converting ? <Spinner /> : null}
            >
              {converting ? 'Converting & preparing OHIF...' : 'Convert & Open in OHIF'}
            </Button>
            <Button variant="ghost" onClick={onRefresh} icon="↻">
              Refresh registry
            </Button>
          </div>
          <div className="hint">
            The backend orchestrates NIfTI→DICOM conversion and upload before launching the OHIF URL for the selected
            study.
          </div>
        </div>
      </div>
    </section>
  );
}
