// /settings — opened with the gear in the top bar: the coach's name, the
// e-mail (read-only: the login, changed only by the maintenance script),
// Change password, Log out and the About link.
// English is the only coach language in the MVP, so there is no language switch.
import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { updateDisplayName } from '../api/auth';
import { ApiError } from '../api/client';
import chevronIcon from '../assets/icons/chevron-right.svg';
import lockIcon from '../assets/icons/lock.svg';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { ChangePasswordDialog } from '../components/ChangePasswordDialog';
import { PageHeader } from '../components/PageHeader';
import { useAppState } from '../state/appState';
import { useAuth } from '../state/auth';

export const NAME_MAX_LENGTH = 80;

/** The same clean-up as the backend: trimmed, inner spaces collapsed. */
function cleanName(name: string): string {
  return name.trim().replace(/\s+/g, ' ');
}

function ProfileCard() {
  const { account, setAccount } = useAuth();
  const { notify } = useAppState();
  const saved = account?.display_name ?? '';
  const [name, setName] = useState(saved);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const changed = cleanName(name) !== saved;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || !changed) return;
    const clean = cleanName(name);
    if (!clean) {
      setError('Enter your name.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const next = await updateDisplayName(clean);
      setAccount(next);
      setName(next.display_name);
      notify('Name saved', 'info');
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.userMessage : 'Something went wrong.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Profile">
      <form className="profile-form" onSubmit={submit} noValidate>
        <div className="field">
          <label htmlFor="profile-name">Name</label>
          <input
            id="profile-name"
            autoComplete="name"
            maxLength={NAME_MAX_LENGTH}
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? 'profile-name-error profile-name-hint' : 'profile-name-hint'}
          />
          {error && (
            <p id="profile-name-error" className="field__error" role="alert">
              {error}
            </p>
          )}
          <p id="profile-name-hint" className="field__hint">
            Participants see it on the check-in page.
          </p>
        </div>
        <div className="field">
          <label htmlFor="profile-email">Email</label>
          <div className="readonly-input">
            <input
              id="profile-email"
              value={account?.email ?? ''}
              readOnly
              aria-describedby="profile-email-hint"
            />
            <img src={lockIcon} alt="" width={16} height={16} />
          </div>
          <p id="profile-email-hint" className="field__hint">
            Your login. Only the admin can change it.
          </p>
        </div>
        <div>
          <Button type="submit" variant="dark" disabled={busy || !changed}>
            Save
          </Button>
        </div>
      </form>
    </Card>
  );
}

export function SettingsPage() {
  const { signOut } = useAuth();
  const { notify } = useAppState();
  const navigate = useNavigate();
  const [changingPassword, setChangingPassword] = useState(false);
  const [leaving, setLeaving] = useState(false);

  const logOut = async () => {
    setLeaving(true);
    try {
      await signOut();
    } catch {
      // the state is 'out' anyway; the cookie expires by itself
    }
    navigate('/login', { replace: true });
  };

  return (
    <div className="page-narrow settings">
      <PageHeader title="Settings" />
      <ProfileCard />
      <Card title="Password">
        <button type="button" className="row-button" onClick={() => setChangingPassword(true)}>
          <span>Change password</span>
          <img src={chevronIcon} alt="" width={16} height={16} />
        </button>
      </Card>
      <Card className="settings-about">
        <Link to="/about" className="row-link">
          <span>About Kinetune</span>
          <img src={chevronIcon} alt="" width={16} height={16} />
        </Link>
      </Card>
      <Button variant="secondary" size="large" block onClick={logOut} disabled={leaving}>
        Log out
      </Button>
      {changingPassword && (
        <ChangePasswordDialog
          onClose={() => setChangingPassword(false)}
          onDone={() => {
            setChangingPassword(false);
            notify('Password changed. Other devices are logged out.', 'info');
          }}
        />
      )}
    </div>
  );
}
