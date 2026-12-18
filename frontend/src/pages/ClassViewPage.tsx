// /sessions/:id/class — the class view (Figma "10 · Class view", US5.2): the plan
// of the class with the coach's decisions, by phase, to teach from. An accepted
// replacement simply takes the place of the original (no mark); accepted
// alternatives stand together in a framed group "Two versions · show both to
// the group" (N.1, N.2); an accepted warning adds the advice "Fewer reps,
// smaller range, slower pace". Opens in any session status (before the check-in
// is closed it is the plan itself). No participant data.
// "Finish class" (Figma "Finish class · confirm sheet") completes a ready class
// and cannot be undone; otherwise the backend completes it 15 minutes after the
// planned end. A class without check-ins asks how many people came and is
// completed at once. Then "Class completed".
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ApiError } from '../api/client';
import { finishClass, getClassPlan, getSession } from '../api/sessions';
import checkIcon from '../assets/icons/check-large.svg';
import { Button } from '../components/Button';
import { Dialog } from '../components/Dialog';
import { PresentDialog } from '../components/PresentDialog';
import { SessionStatusChip } from '../components/SessionList';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { buttonClass } from '../components/buttonClass';
import { useAsync } from '../hooks/useAsync';
import { PHASES, type ClassItem, type SessionDetail } from '../types/api';
import { autoFinishText, classFactsText } from '../utils/classText';
import { formatDay, formatMinutes } from '../utils/format';
import { PHASE_LABEL } from '../utils/planBuilder';
import { formatTimeRange } from '../utils/sessionTime';
import { planLine } from '../utils/sessionText';

function ForkIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="14"
      height="14"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
    >
      <path d="M8 14V9M8 9 4 4M8 9l4-5M4 4v2.5M4 4h2.5M12 4v2.5M12 4H9.5" />
    </svg>
  );
}

function ClockIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="14"
      height="14"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
    >
      <circle cx="8" cy="8" r="6" />
      <path d="M8 4.75V8l2 1.5" />
    </svg>
  );
}

function Advice() {
  return (
    <p className="class-item__advice">
      <svg
        viewBox="0 0 16 16"
        width="14"
        height="14"
        aria-hidden="true"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      >
        <circle cx="8" cy="8" r="6" />
        <path d="M8 4.75v3.75M8 11v.25" />
      </svg>
      Fewer reps, smaller range, slower pace
    </p>
  );
}

function ClassRow({ item }: { item: ClassItem }) {
  if (item.alternatives.length > 0) {
    const versions = [
      { exercise: item.exercise, reps_count: item.reps_count, duration_sec: item.duration_sec },
      ...item.alternatives,
    ];
    return (
      <li className="class-group">
        <p className="class-group__note">
          <ForkIcon />
          {versions.length === 2 ? 'Two versions' : `${versions.length} versions`} · show both to
          the group
        </p>
        <ol className="class-group__versions">
          {versions.map((v, i) => (
            <li key={v.exercise.id} className="class-item class-item--version">
              <span className="class-item__number">
                {item.position}.{i + 1}
              </span>
              <span className="class-item__text">
                <span className="class-item__name">{v.exercise.name}</span>
                <span className="class-item__facts">
                  {classFactsText(v.exercise, item.side, v.reps_count, v.duration_sec)}
                </span>
                {i === 0 && item.keep_in_mind && <Advice />}
              </span>
            </li>
          ))}
        </ol>
      </li>
    );
  }
  return (
    <li className="class-item">
      <span className="class-item__number">{item.position}</span>
      <span className="class-item__text">
        <span className="class-item__name">{item.exercise.name}</span>
        <span className="class-item__facts">
          {classFactsText(item.exercise, item.side, item.reps_count, item.duration_sec)}
        </span>
        {item.keep_in_mind && <Advice />}
      </span>
    </li>
  );
}

function whenLine(session: SessionDetail): string {
  return `${formatDay(session.starts_at)} · ${formatTimeRange(session.starts_at, session.ends_at)}`;
}

export function ClassViewPage() {
  const { id } = useParams();
  const sessionId = Number(id);
  const loaded = useAsync(() => getSession(sessionId), [sessionId]);
  const plan = useAsync(() => getClassPlan(sessionId), [sessionId]);
  const [finished, setFinished] = useState<SessionDetail | null>(null);
  const [sheet, setSheet] = useState<'confirm' | 'present' | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!Number.isInteger(sessionId) || sessionId < 1 || loaded.error?.status === 404) {
    return (
      <StateMessage
        title="Session not found"
        message="It may have been deleted. Go back to the sessions list."
      />
    );
  }
  if (loaded.error || plan.error) {
    const cause = loaded.error ?? plan.error;
    return (
      <StateMessage
        kind="error"
        title="The class could not be loaded"
        message={cause?.userMessage ?? ''}
        onRetry={() => {
          loaded.reload();
          plan.reload();
        }}
      />
    );
  }
  const session = loaded.data;
  if (!session || !plan.data) return <SkeletonRows />;

  if (finished) {
    return (
      <div className="class-done">
        <header className="class-view__head">
          <p className="muted">{whenLine(finished)}</p>
          <SessionStatusChip session={finished} />
        </header>
        <section className="class-done__body" aria-labelledby="class-done-title">
          <span className="class-done__disc">
            <img src={checkIcon} alt="" width={32} height={32} />
          </span>
          <h1 id="class-done-title" className="class-done__title">
            Class completed
          </h1>
          <p className="muted">
            {finished.group_name} · {finished.plan.title}. The class is saved as completed.
          </p>
        </section>
        <Link to="/sessions" className={buttonClass({ size: 'large', block: true })}>
          Back to sessions
        </Link>
      </div>
    );
  }

  async function finish(present?: number) {
    setBusy(true);
    setError(null);
    try {
      const done = await finishClass(sessionId, present);
      setSheet(null);
      setFinished(done);
    } catch (cause) {
      const text =
        cause instanceof ApiError ? cause.userMessage : 'The class could not be finished.';
      setError(text);
      loaded.reload();
    } finally {
      setBusy(false);
    }
  }

  const ready = session.status === 'reviewed';
  const withoutCheckins = session.status === 'open' && session.checkin_count === 0;
  const preparing =
    session.status === 'closed' || (session.status === 'open' && session.checkin_count > 0);

  return (
    <div className="class-view">
      <Link to={`/sessions/${session.id}`} className="breadcrumb">
        ‹ Session
      </Link>
      <header className="class-view__head">
        <p className="muted">{whenLine(session)}</p>
        <h1 className="session-page__title">{session.group_name}</h1>
        <p className="session-page__facts">
          <span className="muted">{planLine(session)}</span>
          {session.status === 'done' && <SessionStatusChip session={session} />}
        </p>
      </header>

      {PHASES.map((phase) => {
        const items = plan.data!.items.filter((i) => i.phase === phase);
        if (items.length === 0) return null;
        const seconds = items.reduce((sum, i) => sum + i.duration_sec, 0);
        return (
          <section key={phase} className="class-view__phase" aria-labelledby={`class-${phase}`}>
            <div className="locked-plan__phase-head">
              <h2 id={`class-${phase}`}>{PHASE_LABEL[phase]}</h2>
              <span className="muted">{formatMinutes(seconds)}</span>
            </div>
            <ol className="class-view__items">
              {items.map((item) => (
                <ClassRow key={item.plan_item_id} item={item} />
              ))}
            </ol>
          </section>
        );
      })}

      <div className="class-view__footer">
        {(ready || withoutCheckins) && (
          <>
            <Button
              size="large"
              block
              onClick={() => {
                setError(null);
                setSheet(ready ? 'confirm' : 'present');
              }}
            >
              Finish class
            </Button>
            {ready && (
              <p className="hint class-view__auto">
                <ClockIcon />
                {autoFinishText(session.ends_at)}
              </p>
            )}
          </>
        )}
        {preparing && (
          <p className="notice">
            {session.status === 'open'
              ? 'People have checked in. Close the check-in and prepare the class before you finish it.'
              : 'Finish the preparation before you finish the class.'}{' '}
            <Link to={`/sessions/${session.id}`}>Open the session</Link>
          </p>
        )}
      </div>

      {sheet === 'confirm' && (
        <Dialog title="Finish this class?" onClose={() => setSheet(null)}>
          <p>The class will be marked as completed. You can’t undo this.</p>
          {error && (
            <p className="field__error" role="alert">
              {error}
            </p>
          )}
          <div className="dialog__actions">
            <Button size="large" block disabled={busy} onClick={() => void finish()}>
              Finish class
            </Button>
            <Button variant="secondary" size="large" block onClick={() => setSheet(null)}>
              Keep going
            </Button>
          </div>
        </Dialog>
      )}
      {sheet === 'present' && (
        <PresentDialog
          finishing
          checkinCount={0}
          busy={busy}
          error={error}
          onClose={() => setSheet(null)}
          onSubmit={(present) => void finish(present)}
        />
      )}
    </div>
  );
}
