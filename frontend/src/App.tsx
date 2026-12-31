// Routes of the SPA. Main sections use the shell with the tab bar on mobile;
// inner screens (exercise card, plan, session, group history, Settings, About, 404) use the shell with a Back
// button; the full-screen QR code, the login page and the participant's check-in (/c/:token)
// have no shell. Coach screens sit inside RequireAuth (login first); /login and /about are
// public; /c/:token is outside the auth state altogether.
// The library tabs are routes under /library; the old addresses redirect.
import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes, useParams } from 'react-router-dom';
import { Layout } from './components/Layout';
import { PageFallback } from './components/PageFallback';
import { RequireAuth } from './components/RequireAuth';
import { AuthProvider } from './state/AuthProvider';
import { screen } from './utils/screen';

// Every screen is its own file, loaded when it is opened: a participant downloads the
// check-in form without the coach screens, and the plan builder comes only with a plan.
const AboutPage = screen('/about', () => import('./pages/AboutPage').then((m) => m.AboutPage));
const CheckinPage = screen('/c/:token', () =>
  import('./pages/CheckinPage').then((m) => m.CheckinPage),
);
const ClassViewPage = screen('/sessions/:id/class', () =>
  import('./pages/ClassViewPage').then((m) => m.ClassViewPage),
);
const ExerciseDetailPage = screen('/library/exercises/:id', () =>
  import('./pages/ExerciseDetailPage').then((m) => m.ExerciseDetailPage),
);
const ExerciseListPage = screen('/library/exercises', () =>
  import('./pages/ExerciseListPage').then((m) => m.ExerciseListPage),
);
const FamiliesPage = screen('/library/families', () =>
  import('./pages/FamiliesPage').then((m) => m.FamiliesPage),
);
const GroupHistoryPage = screen('/groups', () =>
  import('./pages/GroupHistoryPage').then((m) => m.GroupHistoryPage),
);
const LoginPage = screen('/login', () => import('./pages/LoginPage').then((m) => m.LoginPage));
const NotFoundPage = lazy(() =>
  import('./pages/NotFoundPage').then((m) => ({ default: m.NotFoundPage })),
);
const PlanBuilderPage = screen('/plans/:id', () =>
  import('./pages/PlanBuilderPage').then((m) => m.PlanBuilderPage),
);
const PlansPage = screen('/plans', () => import('./pages/PlansPage').then((m) => m.PlansPage));
const RulesPage = screen('/rules', () => import('./pages/RulesPage').then((m) => m.RulesPage));
const SessionPage = screen('/sessions/:id', () =>
  import('./pages/SessionPage').then((m) => m.SessionPage),
);
const SessionQrPage = screen('/sessions/:id/qr', () =>
  import('./pages/SessionQrPage').then((m) => m.SessionQrPage),
);
const SessionsPage = screen('/sessions', () =>
  import('./pages/SessionsPage').then((m) => m.SessionsPage),
);
const SettingsPage = screen('/settings', () =>
  import('./pages/SettingsPage').then((m) => m.SettingsPage),
);

/** /exercises/:id (old address) -> /library/exercises/:id */
function OldExerciseRedirect() {
  const { id } = useParams();
  return <Navigate to={`/library/exercises/${id ?? ''}`} replace />;
}

export function App() {
  return (
    <Suspense fallback={<PageFallback />}>
      <Routes>
        {/* the participant's anonymous check-in: public, never asks for the coach */}
        <Route path="/c/:token" element={<CheckinPage />} />
        <Route element={<AuthProvider />}>
          <Route path="/login" element={<LoginPage />} />
          {/* readable without login (linked from the login page) */}
          <Route element={<Layout inner />}>
            <Route path="/about" element={<AboutPage />} />
          </Route>
          {/* every coach screen: only for a logged-in coach, else /login */}
          <Route element={<RequireAuth />}>
            {/* full screen for a projector: no navigation */}
            <Route path="/sessions/:id/qr" element={<SessionQrPage />} />
            <Route element={<Layout />}>
              <Route index element={<Navigate to="/sessions" replace />} />
              <Route path="/sessions" element={<SessionsPage />} />
              <Route path="/plans" element={<PlansPage />} />
              <Route path="/library" element={<Navigate to="/library/exercises" replace />} />
              <Route path="/library/exercises" element={<ExerciseListPage />} />
              <Route path="/library/families" element={<FamiliesPage />} />
              <Route path="/rules" element={<RulesPage />} />
              <Route path="/exercises" element={<Navigate to="/library/exercises" replace />} />
              <Route path="/families" element={<Navigate to="/library/families" replace />} />
              <Route path="/exercises/:id" element={<OldExerciseRedirect />} />
            </Route>
            <Route element={<Layout inner />}>
              <Route path="/library/exercises/:id" element={<ExerciseDetailPage />} />
              {/* one route for /plans/new and /plans/:id: creating the plan keeps the same page */}
              <Route path="/plans/:id" element={<PlanBuilderPage />} />
              <Route path="/sessions/:id" element={<SessionPage />} />
              <Route path="/sessions/:id/class" element={<ClassViewPage />} />
              {/* ?name=<group>: a group is only a name, it may contain any character */}
              <Route path="/groups" element={<GroupHistoryPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Route>
        </Route>
      </Routes>
    </Suspense>
  );
}
