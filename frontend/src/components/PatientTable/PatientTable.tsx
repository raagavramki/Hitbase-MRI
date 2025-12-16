import './PatientTable.css';

interface PatientTableProps {
  patients: string[];
  allPatientsCount: number;
  selectedId: string | null;
  onSelect: (patientId: string) => void;
  loading: boolean;
  searchTerm: string;
  onSearchChange: (term: string) => void;
}

export function PatientTable({
  patients,
  allPatientsCount,
  selectedId,
  onSelect,
  loading,
  searchTerm,
  onSearchChange,
}: PatientTableProps) {
  return (
    <section className="panel">
      <div className="panel-header">
        <div>
          <div className="panel-header-title">Patients</div>
          <div className="panel-header-sub">Search and select a BraTS patient ID to prepare an OHIF-ready study.</div>
        </div>
        <div className="badge-soft">
          {loading ? 'Loading...' : `${allPatientsCount} patient${allPatientsCount !== 1 ? 's' : ''}`}
        </div>
      </div>

      <div className="controls-row">
        <div className="search-group">
          <span className="search-icon">🔍</span>
          <input
            className="search-input"
            type="text"
            placeholder="Search by patient ID (exact or partial)..."
            value={searchTerm}
            onChange={(e) => onSearchChange(e.target.value)}
          />
        </div>
        <div className="count-pill">
          <span className="pill-highlight">{patients.length}</span> visible · {allPatientsCount} total
        </div>
      </div>

      <div className="table-container">
        <table className="table">
          <thead>
            <tr>
              <th style={{ width: '52%' }}>Patient ID</th>
              <th style={{ width: '24%' }}>Origin</th>
              <th style={{ width: '24%' }}>Status</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr className="empty-row">
                <td colSpan={3}>Loading patients...</td>
              </tr>
            ) : patients.length === 0 ? (
              <tr className="empty-row">
                <td colSpan={3}>No patients match this search.</td>
              </tr>
            ) : (
              patients.map((patientId) => (
                <tr
                  key={patientId}
                  className={selectedId === patientId ? 'selected' : ''}
                  onClick={() => onSelect(patientId)}
                >
                  <td>{patientId}</td>
                  <td>BraTS NIfTI</td>
                  <td>
                    <span className="pill">
                      <span className="pill-dot gray"></span>
                      <span>Ready</span>
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
