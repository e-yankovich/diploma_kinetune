// Layout route around every coach screen: renders them only for a logged-in
// coach. Without a session it sends the coach to /login and remembers the
// address, so the login returns to the same screen.
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../state/auth';
import { StateMessage } from './StateMessage';

export interface LoginState {
  /** the address to return to after the login */
  from?: string;
}

export function RequireAuth() {
  const { status, recheck } = useAuth();
  const location = useLocation();

  if (status === 'in') return <Outlet />;
  if (status === 'out') {
    const from = `${location.pathname}${location.search}${location.hash}`;
    return <Navigate to="/login" replace state={{ from } satisfies LoginState} />;
  }
  if (status === 'error') {
    return (
      <main className="auth-wait" id="main">
        <StateMessage
          kind="error"
          title="Cannot reach the server"
          message="Check your connection and try again."
          onRetry={recheck}
        />
      </main>
    );
  }
  // checking: a short moment on the first load; an empty page avoids a flash
  return <main className="auth-wait" id="main" aria-busy="true" />;
}
