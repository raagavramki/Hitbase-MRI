import { useState } from 'react';
import { Toaster } from 'react-hot-toast';
import { Sidebar } from './components/Sidebar/Sidebar';
import { PatientTable } from './components/PatientTable/PatientTable';
import { StudyPanel } from './components/StudyPanel/StudyPanel';
import { usePatients } from './features/patients/hooks/usePatients';
import { useConversion } from './features/conversion/hooks/useConversion';
import type { Split } from './types/common.types';
import './App.css';

export function App() {
  const [split, setSplit] = useState<Split>('training');
  const [selectedPatientId, setSelectedPatientId] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState('');

  const { patients, loading: patientsLoading } = usePatients(split);
  const { convertStudy, converting } = useConversion();

  // Filter patients by search term
  const filteredPatients = patients.filter((id) =>
    id.toLowerCase().includes(searchTerm.toLowerCase())
  );

  const handleConvert = async () => {
    if (!selectedPatientId) return;
    await convertStudy(selectedPatientId, split);
  };

  const handleRefresh = () => {
    window.location.reload();
  };

  return (
    <>
      <Toaster
        position="top-right"
        toastOptions={{
          duration: 5000,
          style: {
            background: 'var(--bg-elevated)',
            color: 'var(--text-primary)',
            border: '1px solid var(--border-subtle)',
          },
        }}
      />

      <div className="shell">
        <Sidebar split={split} onSplitChange={setSplit} />

        <main className="main">
          <header className="main-header">
            <div className="main-header-left">
              <div className="main-title">BraTS DICOM Console</div>
              <div className="main-subtitle">
                Patient selection, NIfTI→DICOM conversion, and OHIF launch surface.
              </div>
            </div>
            <div className="environment-pill">
              <span className="dot"></span>
              <span>Cloud Run · Production</span>
            </div>
          </header>

          <section className="content-grid">
            <PatientTable
              patients={filteredPatients}
              allPatientsCount={patients.length}
              selectedId={selectedPatientId}
              onSelect={setSelectedPatientId}
              loading={patientsLoading}
              searchTerm={searchTerm}
              onSearchChange={setSearchTerm}
            />

            <StudyPanel
              selectedPatientId={selectedPatientId}
              onConvert={handleConvert}
              onRefresh={handleRefresh}
              converting={converting}
            />
          </section>
        </main>
      </div>
    </>
  );
}
