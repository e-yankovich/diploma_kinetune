// Settings: Change password (a bottom sheet on phones, a dialog on desktop).
// The rules are checked here for quick feedback and again by the backend,
// which is the authority (current password right, new one 10–256 characters,
// not only spaces, different from the current one). On success this browser
// gets a new session cookie; other devices are logged out.
import { useState, type FormEvent } from 'react';
import { changePassword } from '../api/auth';
import { ApiError } from '../api/client';
import { Button } from './Button';
import { Dialog } from './Dialog';
import { PasswordField } from './PasswordField';

export const PASSWORD_MIN_LENGTH = 10;

interface Errors {
  current?: string;
  next?: string;
  repeat?: string;
  form?: string;
}

interface Props {
  onDone: () => void;
  onClose: () => void;
}

function checkFields(current: string, next: string, repeat: string): Errors {
  const errors: Errors = {};
  if (!current) errors.current = 'Enter your current password.';
  if (next.length < PASSWORD_MIN_LENGTH) {
    errors.next = `Use at least ${PASSWORD_MIN_LENGTH} characters.`;
  } else if (!next.trim()) {
    errors.next = 'The password cannot be only spaces.';
  } else if (current && next === current) {
    errors.next = 'The new password must differ from the current one.';
  }
  if (!errors.next && repeat !== next) errors.repeat = 'The passwords do not match.';
  return errors;
}

/** Field errors of a 422 answer (details[].location = "body.current_password" ...). */
function apiErrors(error: ApiError): Errors {
  const errors: Errors = {};
  for (const detail of error.details) {
    if (detail.location.endsWith('current_password')) errors.current = detail.message;
    else if (detail.location.endsWith('new_password')) errors.next = detail.message;
  }
  if (!errors.current && !errors.next) errors.form = error.userMessage;
  return errors;
}

export function ChangePasswordDialog({ onDone, onClose }: Props) {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [repeat, setRepeat] = useState('');
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    const found = checkFields(current, next, repeat);
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    setBusy(true);
    try {
      await changePassword(current, next);
      onDone();
    } catch (cause) {
      setBusy(false);
      if (cause instanceof ApiError && cause.status === 422) setErrors(apiErrors(cause));
      else
        setErrors({
          form: cause instanceof ApiError ? cause.userMessage : 'Something went wrong.',
        });
    }
  };

  return (
    <Dialog title="Change password" onClose={onClose}>
      <form className="password-form" onSubmit={submit} noValidate>
        <PasswordField
          label="Current password"
          autoComplete="current-password"
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          error={errors.current}
        />
        <PasswordField
          label="New password"
          autoComplete="new-password"
          hint={`At least ${PASSWORD_MIN_LENGTH} characters.`}
          value={next}
          onChange={(e) => setNext(e.target.value)}
          error={errors.next}
        />
        <PasswordField
          label="Repeat new password"
          autoComplete="new-password"
          value={repeat}
          onChange={(e) => setRepeat(e.target.value)}
          error={errors.repeat}
        />
        {errors.form && (
          <p className="form-error" role="alert">
            {errors.form}
          </p>
        )}
        <Button type="submit" size="large" block disabled={busy}>
          {busy ? 'Changing…' : 'Change password'}
        </Button>
        <p className="hint password-form__note">
          You stay logged in on this device. Other devices will need the new password.
        </p>
      </form>
    </Dialog>
  );
}
