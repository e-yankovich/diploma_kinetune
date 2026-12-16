// Password field with a visible label, an optional hint (hidden while an
// error is shown: the error says the same in other words) and error, and a
// Show / Hide button (the text is hidden by default). Used by the login page
// and the Change password dialog.
import { useId, useState, type InputHTMLAttributes } from 'react';
import eyeIcon from '../assets/icons/eye.svg';
import eyeOffIcon from '../assets/icons/eye-off.svg';

type InputProps = Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'id'>;

interface Props extends InputProps {
  label: string;
  hint?: string;
  error?: string;
  /** marks the field red without its own message (login: one message for both fields) */
  invalid?: boolean;
}

export function PasswordField({ label, hint, error, invalid = false, ...input }: Props) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  const describedBy = [
    error ? `${id}-error` : '',
    hint && !error ? `${id}-hint` : '',
    input['aria-describedby'] ?? '',
  ]
    .filter(Boolean)
    .join(' ');
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="password-input">
        <input
          {...input}
          id={id}
          type={visible ? 'text' : 'password'}
          maxLength={256}
          aria-invalid={error || invalid ? true : undefined}
          aria-describedby={describedBy || undefined}
        />
        <button
          type="button"
          className="password-input__toggle"
          aria-label={visible ? 'Hide password' : 'Show password'}
          aria-pressed={visible}
          aria-controls={id}
          onClick={() => setVisible((v) => !v)}
        >
          <img src={visible ? eyeOffIcon : eyeIcon} alt="" width={20} height={20} />
        </button>
      </div>
      {error && (
        <p id={`${id}-error`} className="field__error">
          {error}
        </p>
      )}
      {hint && !error && (
        <p id={`${id}-hint`} className="field__hint">
          {hint}
        </p>
      )}
    </div>
  );
}
