// Routes of the SPA. Main sections use the shell with the tab bar on mobile;
// inner screens (exercise card, plan, session, Settings, About, 404) use the shell with a Back
// button; the full-screen QR code and the participant's check-in (/c/:token) have no shell.
// The library tabs are routes under /library; the old addresses redirect.
import { Navigate, Route, Routes, useParams } from 'react-router-dom';
import { Layout } from './components/Layout';
import { AboutPage } from './pages/AboutPage';
import { CheckinPage } from './pages/CheckinPage';
import { ExerciseDetailPage } from './pages/ExerciseDetailPage';
import { ExerciseListPage } from './pages/ExerciseListPage';
import { FamiliesPage } from './pages/FamiliesPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { PlanBuilderPage } from './pages/PlanBuilderPage';
import { PlansPage } from './pages/PlansPage';
import { SessionPage } from './pages/SessionPage';
import { SessionQrPage } from './pages/SessionQrPage';
import { SessionsPage } from './pages/SessionsPage';
import { SettingsPage } from './pages/SettingsPage';

/** /exercises/:id (old address) -> /library/exercises/:id */
function OldExerciseRedirect() {
  const { id } = useParams();
  return <Navigate to={`/library/exercises/${id ?? ''}`} replace />;
}

export function App() {
  return (
    <Routes>
      {/* the participant's anonymous check-in: public, no coach navigation */}
      <Route path="/c/:token" element={<CheckinPage />} />
      {/* full screen for a projector: no navigation */}
      <Route path="/sessions/:id/qr" element={<SessionQrPage />} />
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/sessions" replace />} />
        <Route path="/sessions" element={<SessionsPage />} />
        <Route path="/plans" element={<PlansPage />} />
        <Route path="/library" element={<Navigate to="/library/exercises" replace />} />
        <Route path="/library/exercises" element={<ExerciseListPage />} />
        <Route path="/library/families" element={<FamiliesPage />} />
        <Route path="/exercises" element={<Navigate to="/library/exercises" replace />} />
        <Route path="/families" element={<Navigate to="/library/families" replace />} />
        <Route path="/exercises/:id" element={<OldExerciseRedirect />} />
      </Route>
      <Route element={<Layout inner />}>
        <Route path="/library/exercises/:id" element={<ExerciseDetailPage />} />
        {/* one route for /plans/new and /plans/:id: creating the plan keeps the same page */}
        <Route path="/plans/:id" element={<PlanBuilderPage />} />
        <Route path="/sessions/:id" element={<SessionPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
