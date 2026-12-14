// Routes of the SPA. Main sections use the shell with the tab bar on mobile;
// inner screens (exercise card, Settings, About, 404) use the shell with a Back button.
import { Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { AboutPage } from './pages/AboutPage';
import { ExerciseDetailPage } from './pages/ExerciseDetailPage';
import { ExerciseListPage } from './pages/ExerciseListPage';
import { FamiliesPage } from './pages/FamiliesPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { PlansPage } from './pages/PlansPage';
import { SessionsPage } from './pages/SessionsPage';
import { SettingsPage } from './pages/SettingsPage';

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/sessions" replace />} />
        <Route path="/sessions" element={<SessionsPage />} />
        <Route path="/plans" element={<PlansPage />} />
        <Route path="/exercises" element={<ExerciseListPage />} />
        <Route path="/families" element={<FamiliesPage />} />
      </Route>
      <Route element={<Layout inner />}>
        <Route path="/exercises/:id" element={<ExerciseDetailPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
