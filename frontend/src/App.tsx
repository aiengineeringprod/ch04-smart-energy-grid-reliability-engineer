import { Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { Dashboard } from './pages/Dashboard';
import { Assets } from './pages/Assets';
import { Forecasts } from './pages/Forecasts';
import { Incidents } from './pages/Incidents';
import { Approvals } from './pages/Approvals';
import { Audit } from './pages/Audit';
import { Ingestion } from './pages/Ingestion';
import { Operations } from './pages/Operations';
import { Glossary } from './pages/kb/Glossary';
import { About } from './pages/kb/About';
import { ToolsFrameworks } from './pages/kb/ToolsFrameworks';
import { ExplainCode } from './pages/kb/ExplainCode';
import { ApiReference } from './pages/kb/ApiReference';
import { CheckUnderstanding } from './pages/kb/CheckUnderstanding';

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="assets" element={<Assets />} />
        <Route path="forecasts" element={<Forecasts />} />
        <Route path="incidents" element={<Incidents />} />
        <Route path="approvals" element={<Approvals />} />
        <Route path="audit" element={<Audit />} />
        <Route path="ingestion" element={<Ingestion />} />
        <Route path="operations" element={<Operations />} />
        <Route path="kb/glossary" element={<Glossary />} />
        <Route path="kb/about" element={<About />} />
        <Route path="kb/tools" element={<ToolsFrameworks />} />
        <Route path="kb/code" element={<ExplainCode />} />
        <Route path="kb/api" element={<ApiReference />} />
        <Route path="kb/quiz" element={<CheckUnderstanding />} />
      </Route>
    </Routes>
  );
}
