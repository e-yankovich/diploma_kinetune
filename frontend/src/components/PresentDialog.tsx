// "Close check-in" sheet (Figma "7 · close check-in sheet"): the coach enters
// how many people are at the class. Default = the number of check-ins (at
// least 1). Fewer than the check-ins is allowed: the recommendations then count
// from the check-ins, and the coach is told so. The same sheet changes the
// number later, while the session is "Check-in closed". "Finish class" of a class
// without check-ins asks for the number here too (Figma notes: "How many people came?").
import { useState } from 'react';
import { plural } from '../utils/format';
import { PRESENT_MAX, PRESENT_MIN, validatePresent } from '../utils/validation';
import { Button } from './Button';
import { Dialog } from './Dialog';

interface Props {
  checkinCount: number;
  /** the number entered before (changing it); empty when closing */
  current?: number | null;
  busy: boolean;
  error?: string | null;
  onSubmit: (present: number) => void;
  onClose: () => void;
  /** "Finish class" of a class without check-ins: the number, then the class is completed */
  finishing?: boolean;
}

export function PresentDialog({
  checkinCount,
  current,
  busy,
  error,
  onSubmit,
  onClose,
  finishing = false,
}: Props) {
  const changing = current !== undefined && current !== null;
  const [text, setText] = useState(String(current ?? Math.max(PRESENT_MIN, checkinCount)));
  const value = Number(text);
  const invalid = validatePresent(value);
  const step = (delta: number) =>
    setText(String(Math.min(PRESENT_MAX, Math.max(PRESENT_MIN, (invalid ? 0 : value) + delta))));

  return (
    <Dialog
      title={
        finishing ? 'How many people came?' : changing ? 'People at the class' : 'Close check-in'
      }
      onClose={onClose}
    >
      <form
        className="present-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (!invalid) onSubmit(value);
        }}
      >
        <p>
          {checkinCount === 0
            ? 'Nobody checked in.'
            : `${plural(checkinCount, 'person', 'people')} checked in.`}{' '}
          {finishing
            ? 'How many people came to the class?'
            : 'How many are at the class right now?'}
        </p>
        <div className="stepper">
          <button
            type="button"
            className="stepper__button"
            aria-label="One less"
            disabled={!invalid && value <= PRESENT_MIN}
            onClick={() => step(-1)}
          >
            −
          </button>
          <label htmlFor="present" className="visually-hidden">
            People at the class
          </label>
          <input
            id="present"
            className="stepper__value"
            inputMode="numeric"
            value={text}
            aria-invalid={invalid ? true : undefined}
            aria-describedby="present-note"
            onChange={(event) => setText(event.target.value.replace(/\D/g, '').slice(0, 3))}
          />
          <button
            type="button"
            className="stepper__button"
            aria-label="One more"
            disabled={!invalid && value >= PRESENT_MAX}
            onClick={() => step(1)}
          >
            +
          </button>
        </div>
        <div id="present-note" aria-live="polite">
          {invalid ? (
            <p className="field__error">{invalid}</p>
          ) : value < checkinCount ? (
            <p className="notice">
              Fewer people than check-ins: the shares will be counted from the{' '}
              {plural(checkinCount, 'check-in')}.
            </p>
          ) : finishing ? (
            <p className="hint">The class will be marked as completed. You can’t undo this.</p>
          ) : (
            <p className="hint">
              Recommendations are counted from this number. You can change it until the preparation
              is finished.
            </p>
          )}
        </div>
        {error && (
          <p className="field__error" role="alert">
            {error}
          </p>
        )}
        <div className="dialog__actions">
          <Button type="submit" size="large" block disabled={busy || Boolean(invalid)}>
            {finishing ? 'Finish class' : changing ? 'Save' : 'Close check-in'}
          </Button>
          <Button variant="secondary" size="large" block onClick={onClose}>
            Cancel
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
