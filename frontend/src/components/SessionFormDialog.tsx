// "New session" / "Edit session" (Figma "6 · New session"): date, start time,
// group, plan. A bottom sheet on phones, a centred dialog on desktop; the plan
// is chosen in a second step of the same dialog ("← Choose a plan").
// The group is free text with suggestions from earlier sessions: the three
// most recent as chips, all of them in the field's list.
// Editing (only while the check-in is open): after the first check-in the
// date is fixed and only the time on the same day can change.
import { useEffect, useMemo, useState } from 'react';
import { ApiError } from '../api/client';
import { listGroupNames, type SessionFields } from '../api/sessions';
import type { PlanSummary, SessionDetail } from '../types/api';
import { formatDay, formatMinutes } from '../utils/format';
import { GROUP_SUGGESTIONS, sameGroup } from '../utils/groupText';
import { formatTime, studioInputs, studioIso } from '../utils/sessionTime';
import {
  GROUP_MAX,
  validateGroup,
  validateSessionDate,
  validateSessionTime,
} from '../utils/validation';
import { Button } from './Button';
import { Dialog } from './Dialog';
import { PlanPicker } from './PlanPicker';

/** The plan shown in the form: from the picker, the plans list or the edited session. */
export type FormPlan = Pick<PlanSummary, 'id' | 'title' | 'duration_sec'>;

interface Props {
  /** the session being edited; none = a new session */
  session?: SessionDetail;
  /** preselected plan of a new session ("Schedule" on a plan) */
  plan?: FormPlan | null;
  onSubmit: (fields: Partial<SessionFields>) => Promise<void>;
  onClose: () => void;
}

type FieldErrors = Partial<Record<'date' | 'time' | 'group' | 'plan', string>>;

/** API validation details (body.starts_at, body.group_name, body.plan_id) -> form fields. */
function fieldErrors(error: ApiError): FieldErrors | null {
  const map: Record<string, keyof FieldErrors> = {
    'body.starts_at': 'date',
    'body.group_name': 'group',
    'body.plan_id': 'plan',
  };
  const errors: FieldErrors = {};
  for (const d of error.details) if (map[d.location]) errors[map[d.location]] = d.message;
  return Object.keys(errors).length ? errors : null;
}

export function SessionFormDialog({ session, plan: preselected, onSubmit, onClose }: Props) {
  const editing = Boolean(session);
  const dateFixed = Boolean(session && session.checkin_count > 0);
  const today = studioInputs(new Date()).date;
  const start = session ? studioInputs(session.starts_at) : null;

  const [step, setStep] = useState<'form' | 'plan'>('form');
  const [date, setDate] = useState(start?.date ?? '');
  const [time, setTime] = useState(start?.time ?? '');
  const [group, setGroup] = useState(session?.group_name ?? '');
  const [plan, setPlan] = useState<FormPlan | null>(
    session ? { ...session.plan } : (preselected ?? null),
  );
  const [groups, setGroups] = useState<string[]>([]);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let alive = true;
    listGroupNames()
      .then((names) => alive && setGroups(names))
      .catch(() => {
        // suggestions are optional
      });
    return () => {
      alive = false;
    };
  }, []);

  const summary = useMemo(() => {
    if (validateSessionDate(date, editing ? '' : today) || validateSessionTime(time) || !plan)
      return null;
    const startsAt = studioIso(date, time);
    const end = new Date(new Date(startsAt).getTime() + plan.duration_sec * 1000).toISOString();
    return `${formatDay(startsAt)} · ${time}–${formatTime(end)} (${formatMinutes(plan.duration_sec)})`;
  }, [date, time, plan, editing, today]);

  function changeGroup(name: string) {
    setGroup(name);
    setErrors((e) => ({ ...e, group: undefined }));
  }

  async function submit() {
    const found: FieldErrors = {};
    const dateError = validateSessionDate(date, dateFixed ? '' : today);
    if (dateError) found.date = dateError;
    const timeError = validateSessionTime(time);
    if (timeError) found.time = timeError;
    const groupError = validateGroup(group);
    if (groupError) found.group = groupError;
    if (!plan) found.plan = 'Choose a ready plan.';
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length > 0 || !plan) return;

    const fields: SessionFields = {
      plan_id: plan.id,
      group_name: group.trim(),
      starts_at: studioIso(date, time),
    };
    // when editing, send only what changed (an unchanged session writes nothing)
    let change: Partial<SessionFields> = fields;
    if (session) {
      change = {};
      if (fields.plan_id !== session.plan.id) change.plan_id = fields.plan_id;
      if (fields.group_name !== session.group_name) change.group_name = fields.group_name;
      if (new Date(fields.starts_at).getTime() !== new Date(session.starts_at).getTime())
        change.starts_at = fields.starts_at;
    }
    setSaving(true);
    try {
      await onSubmit(change);
    } catch (cause) {
      const apiError = cause instanceof ApiError ? cause : null;
      const mapped = apiError ? fieldErrors(apiError) : null;
      if (mapped) setErrors(mapped);
      else setFormError(apiError ? apiError.userMessage : 'The session could not be saved.');
      setSaving(false);
    }
  }

  if (step === 'plan') {
    return (
      <Dialog
        title="Choose a plan"
        onClose={onClose}
        titleExtra={
          <button
            type="button"
            className="icon-button dialog__back"
            aria-label="Back to the session"
            onClick={() => setStep('form')}
          >
            <span aria-hidden="true">‹</span>
          </button>
        }
      >
        <PlanPicker
          selectedId={plan?.id ?? null}
          onPick={(picked) => {
            setPlan(picked);
            setErrors((e) => ({ ...e, plan: undefined }));
            setStep('form');
          }}
        />
      </Dialog>
    );
  }

  const recentGroups = groups.slice(0, 3);
  // a name typed differently would start a separate history; the list is complete below the limit
  const newGroup =
    groups.length > 0 &&
    groups.length < GROUP_SUGGESTIONS &&
    group.trim() !== '' &&
    !groups.some((name) => sameGroup(name, group));
  return (
    <Dialog title={editing ? 'Edit session' : 'New session'} onClose={onClose}>
      <form
        className="session-form"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <div className="session-form__when">
          <div className="field">
            <label htmlFor="session-date">Date</label>
            <input
              id="session-date"
              type="date"
              value={date}
              min={dateFixed ? undefined : today}
              disabled={dateFixed}
              aria-invalid={errors.date ? true : undefined}
              aria-describedby={errors.date ? 'session-date-error' : undefined}
              onChange={(e) => setDate(e.target.value)}
            />
            {errors.date && (
              <p id="session-date-error" className="field__error">
                {errors.date}
              </p>
            )}
          </div>
          <div className="field">
            <label htmlFor="session-time">Start time</label>
            <input
              id="session-time"
              type="time"
              value={time}
              aria-invalid={errors.time ? true : undefined}
              aria-describedby={errors.time ? 'session-time-error' : undefined}
              onChange={(e) => setTime(e.target.value)}
            />
            {errors.time && (
              <p id="session-time-error" className="field__error">
                {errors.time}
              </p>
            )}
          </div>
        </div>
        {dateFixed && (
          <p className="hint">
            People have already checked in, so the date is fixed. The time can still change on the
            same day.
          </p>
        )}

        <div className="field">
          <label htmlFor="session-group">Group</label>
          <input
            id="session-group"
            list="session-groups"
            value={group}
            maxLength={GROUP_MAX}
            placeholder="e.g. Tuesday evening"
            autoComplete="off"
            aria-invalid={errors.group ? true : undefined}
            aria-describedby={
              errors.group ? 'session-group-error' : newGroup ? 'session-group-hint' : undefined
            }
            onChange={(e) => changeGroup(e.target.value)}
          />
          <datalist id="session-groups">
            {groups.map((name) => (
              <option key={name} value={name} />
            ))}
          </datalist>
          {errors.group && (
            <p id="session-group-error" className="field__error">
              {errors.group}
            </p>
          )}
          {newGroup && !errors.group && (
            <p id="session-group-hint" className="field__hint">
              New group. If you meant one of your groups, choose its name so that the history stays
              together.
            </p>
          )}
          {recentGroups.length > 0 && (
            <div className="chip-list" role="group" aria-label="Recent groups">
              {recentGroups.map((name) => (
                <button
                  key={name}
                  type="button"
                  className="suggestion"
                  aria-pressed={sameGroup(group, name)}
                  onClick={() => changeGroup(name)}
                >
                  {name}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="field">
          <span className="field__label" id="session-plan-label">
            Plan
          </span>
          <button
            type="button"
            className="plan-field"
            aria-labelledby="session-plan-label session-plan-value"
            aria-invalid={errors.plan ? true : undefined}
            aria-describedby={errors.plan ? 'session-plan-error' : undefined}
            onClick={() => setStep('plan')}
          >
            <span id="session-plan-value" className="plan-field__title">
              {plan ? plan.title : 'Choose a plan'}
            </span>
            {plan && <span className="muted">{formatMinutes(plan.duration_sec)}</span>}
            <span aria-hidden="true">›</span>
          </button>
          {errors.plan && (
            <p id="session-plan-error" className="field__error">
              {errors.plan}
            </p>
          )}
        </div>

        {summary && (
          <p className="session-form__summary">
            {summary}.{' '}
            {editing
              ? 'The check-in link stays the same.'
              : 'The check-in link works right after you create the session.'}
          </p>
        )}
        {formError && (
          <p className="field__error" role="alert">
            {formError}
          </p>
        )}
        <div className="dialog__actions dialog__actions--row">
          <Button variant="secondary" size="large" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" size="large" disabled={saving}>
            {editing ? 'Save' : 'Create session'}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
