// /login — the coach logs in with e-mail and password. Public, without the
// coach navigation. No sign-up and no "forgot password": accounts are made
// and reset by the maintenance script (docs/backend/README.md).
// One message for a wrong e-mail or password, so the page never tells which
// e-mail has an account. After the login the coach returns to the screen
// that asked for it (RequireAuth), else to Sessions.
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { ApiError } from '../api/client';
import { Button } from '../components/Button';
import { PasswordField } from '../components/PasswordField';
import type { LoginState } from '../components/RequireAuth';
import { useAuth } from '../state/auth';

const WRONG_CREDENTIALS = 'Wrong email or password. Check them and try again.';

/** Only addresses inside the app (a path), never another site. */
function safeTarget(from: string | undefined): string {
  if (!from || !from.startsWith('/') || from.startsWith('//') || from.startsWith('/login')) {
    return '/sessions';
  }
  return from;
}

export function LoginPage() {
  const { status, signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const target = safeTarget((location.state as LoginState | null)?.from);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [wrongCredentials, setWrongCredentials] = useState(false);
  const [busy, setBusy] = useState(false);

  if (status === 'in' && !busy) return <Navigate to={target} replace />;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    if (!email.trim() || !password) {
      setWrongCredentials(false);
      setError('Enter your email and password.');
      return;
    }
    setBusy(true);
    setError('');
    setWrongCredentials(false);
    try {
      await signIn(email, password);
      navigate(target, { replace: true });
    } catch (cause) {
      setBusy(false);
      if (cause instanceof ApiError && cause.status === 401) {
        setWrongCredentials(true);
        setError(WRONG_CREDENTIALS);
      } else {
        setError(cause instanceof ApiError ? cause.userMessage : 'Something went wrong.');
      }
    }
  };

  return (
    <div className="login-page">
      <p className="login-page__brand">Kinetune</p>
      <main className="login-card" id="main">
        <h1 className="login-card__title">Log in</h1>
        <p className="login-card__lead">
          For coaches. Participants don’t need an account — they check in with the class link.
        </p>
        <form className="login-form" onSubmit={submit} noValidate>
          <div className="field">
            <label htmlFor="login-email">Email</label>
            <input
              id="login-email"
              type="email"
              autoComplete="username"
              inputMode="email"
              autoCapitalize="none"
              spellCheck={false}
              maxLength={320}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={wrongCredentials || undefined}
              aria-describedby={error ? 'login-error' : undefined}
            />
          </div>
          <PasswordField
            label="Password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            invalid={wrongCredentials}
            aria-describedby={error ? 'login-error' : undefined}
          />
          {error && (
            <p id="login-error" className="form-error" role="alert">
              {error}
            </p>
          )}
          <Button type="submit" size="large" block disabled={busy}>
            {busy ? 'Logging in…' : 'Log in'}
          </Button>
        </form>
        <p className="login-card__note">No account or forgot the password? Ask the studio admin.</p>
        <p className="login-card__note">
          <Link to="/about">About Kinetune</Link>
        </p>
      </main>
    </div>
  );
}
