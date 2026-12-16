// /sessions/:id — one session (Figma "7 · Session"). While the check-in is open:
// the live number of check-ins (polled every 5 s), the check-in link with its
// QR code, "Copy link", "Show QR", "Close check-in" with the number of people
// present, and editing or deleting the session. After closing: the check-in
// summary (group counts only, US3.4) with the number of people present, which
// can change while the session is closed. It is not shown while the check-in is
// open: a live summary would let the coach link a new answer to the person who
// has just scanned the code. The recommendations come with plan step 7.
import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ApiError } from '../api/client';
import {
  checkinLink,
  closeCheckin,
  deleteSession,
  getCheckinSummary,
  getSession,
  updateSession,
  type SessionFields,
} from '../api/sessions';
import { Button } from '../components/Button';
import { CheckinSummaryCard } from '../components/CheckinSummaryCard';
import { Dialog } from '../components/Dialog';
import { PresentDialog } from '../components/PresentDialog';
import { QrCode } from '../components/QrCode';
import { SessionFormDialog } from '../components/SessionFormDialog';
import { SessionStatusChip } from '../components/SessionList';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { buttonClass } from '../components/buttonClass';
import { useAsync } from '../hooks/useAsync';
import { useCheckinCount } from '../hooks/useSessions';
import { useAppState } from '../state/appState';
import type { SessionDetail } from '../types/api';
import { plural } from '../utils/format';
import { notCompletedHint, planLine, startText } from '../utils/sessionText';

type Sheet = 'close' | 'present' | 'edit' | 'delete' | null;

function errorText(cause: unknown, fallback: string): string {
  return cause instanceof ApiError ? cause.userMessage : fallback;
}

export function SessionPage() {
  const { id } = useParams();
  const sessionId = Number(id);
  const navigate = useNavigate();
  const [search, setSearch] = useSearchParams();
  const { notify } = useAppState();
  const loaded = useAsync(() => getSession(sessionId), [sessionId]);
  const [session, setSession] = useState<SessionDetail | null>(null);
  const [sheet, setSheet] = useState<Sheet>(null);
  const [busy, setBusy] = useState(false);
  const [sheetError, setSheetError] = useState<string | null>(null);

  useEffect(() => {
    if (loaded.data) setSession(loaded.data);
  }, [loaded.data]);

  // "Close check-in" on the sessions home opens this page with ?close=1
  useEffect(() => {
    if (session?.status === 'open' && search.get('close') === '1') {
      setSheet('close');
      setSearch({}, { replace: true });
    }
  }, [session, search, setSearch]);

  const live = useCheckinCount(
    sessionId,
    session?.checkin_count ?? 0,
    session?.status ?? 'closed',
    Boolean(session),
  );

  // group counts after closing; loaded again when the number present changes
  const summaryReady = Boolean(session && session.status !== 'open');
  const summary = useAsync(
    () => (summaryReady ? getCheckinSummary(sessionId) : Promise.resolve(null)),
    [sessionId, summaryReady, session?.participants_present],
  );

  // closed in another tab or on another device: show the new state
  useEffect(() => {
    if (session?.status === 'open' && live.status !== 'open') loaded.reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live.status]);

  if (!Number.isInteger(sessionId) || sessionId < 1 || loaded.error?.status === 404) {
    return (
      <StateMessage
        title="Session not found"
        message="It may have been deleted. Go back to the sessions list."
      />
    );
  }
  if (loaded.error && !session) {
    return (
      <StateMessage
        kind="error"
        title="The session could not be loaded"
        message={loaded.error.userMessage}
        onRetry={loaded.reload}
      />
    );
  }
  if (!session) return <SkeletonRows />;

  const open = session.status === 'open';
  const count = open ? live.count : session.checkin_count;
  const link = checkinLink(session.checkin_token);

  function openSheet(next: Sheet) {
    setSheetError(null);
    setBusy(false);
    setSheet(next);
  }

  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true);
    setSheetError(null);
    try {
      await action();
      setSheet(null);
    } catch (cause) {
      setSheetError(errorText(cause, fallback));
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      notify('Link copied', 'info');
    } catch {
      notify('The link could not be copied. Select it and copy it by hand.');
    }
  }

  async function save(change: Partial<SessionFields>) {
    if (Object.keys(change).length === 0) {
      setSheet(null);
      return;
    }
    const saved = await updateSession(sessionId, change);
    setSession(saved);
    setSheet(null);
    notify('Session saved', 'info');
  }

  return (
    <div className="session-page">
      <Link to="/sessions" className="breadcrumb">
        ‹ Sessions
      </Link>
      <header className="session-page__head">
        <p className="muted">{startText(session.starts_at)}</p>
        <h1 className="session-page__title">{session.group_name}</h1>
        <p className="session-page__facts">
          <span className="muted">{planLine(session)}</span>
          <SessionStatusChip session={session} />
        </p>
      </header>

      {session.display_status === 'not_completed' && (
        <p className="notice">{notCompletedHint(session)}</p>
      )}

      <div className="session-page__columns">
        {open && (
          <section className="card count-card" aria-label="Check-ins">
            <span className="count-card__number" aria-live="polite">
              {count}
            </span>
            <span>
              <strong>checked in</strong>
              <span className="count-card__note">Updates live</span>
            </span>
          </section>
        )}
        {open && (
          <section className="card share-card" aria-labelledby="share-title">
            <h2 id="share-title" className="card__title">
              Share before class
            </h2>
            <p className="muted">
              Send the link to the group chat or show the QR code in the studio.
            </p>
            <QrCode value={link} label="QR code of the check-in link" className="share-card__qr" />
            <p className="link-box">{link}</p>
            <div className="share-card__actions">
              <Button variant="secondary" onClick={() => void copy()}>
                Copy link
              </Button>
              <Link
                to={`/sessions/${session.id}/qr`}
                className={buttonClass({ variant: 'secondary' })}
              >
                Show QR
              </Link>
            </div>
          </section>
        )}
        <div className="session-page__main">
          {!open && summary.data && (
            <CheckinSummaryCard
              summary={summary.data}
              onChangePresent={session.status === 'closed' ? () => openSheet('present') : undefined}
            />
          )}
          {!open && summary.error && (
            <StateMessage
              kind="error"
              title="The check-in summary could not be loaded"
              message={summary.error.userMessage}
              onRetry={summary.reload}
            />
          )}
          {session.status === 'closed' && (
            <p className="hint">The recommendations for this class will appear here.</p>
          )}

          <Link to={`/plans/${session.plan.id}`} className="card plan-link">
            <span>
              <span className="plan-link__label">Class plan</span>
              <span className="plan-link__title">
                {session.plan.title} · {plural(session.plan.item_count, 'exercise')}
              </span>
            </span>
            <span aria-hidden="true">›</span>
          </Link>

          {open && (
            <div className="session-page__close">
              <Button size="large" block onClick={() => openSheet('close')}>
                Close check-in
              </Button>
              <p className="hint">
                Close it when the class is about to start. You will enter how many people came, and
                recommendations will appear.
              </p>
            </div>
          )}

          {open && (
            <div className="session-page__manage">
              <Button variant="secondary" onClick={() => openSheet('edit')}>
                Edit session
              </Button>
              <Button
                variant="secondary"
                disabled={count > 0}
                aria-describedby={count > 0 ? 'delete-note' : undefined}
                onClick={() => openSheet('delete')}
              >
                Delete session
              </Button>
              {count > 0 && (
                <p id="delete-note" className="hint">
                  People have checked in, so the session can’t be deleted.
                </p>
              )}
            </div>
          )}
        </div>
      </div>

      {sheet === 'close' && (
        <PresentDialog
          checkinCount={count}
          busy={busy}
          error={sheetError}
          onClose={() => setSheet(null)}
          onSubmit={(present) =>
            void run(async () => {
              setSession(await closeCheckin(sessionId, present));
              notify('Check-in closed', 'info');
            }, 'The check-in could not be closed.')
          }
        />
      )}
      {sheet === 'present' && (
        <PresentDialog
          checkinCount={session.checkin_count}
          current={session.participants_present}
          busy={busy}
          error={sheetError}
          onClose={() => setSheet(null)}
          onSubmit={(present) =>
            void run(async () => {
              setSession(await updateSession(sessionId, { participants_present: present }));
              notify('Number of people saved', 'info');
            }, 'The number could not be saved.')
          }
        />
      )}
      {sheet === 'edit' && (
        <SessionFormDialog
          session={{ ...session, checkin_count: count }}
          onSubmit={save}
          onClose={() => setSheet(null)}
        />
      )}
      {sheet === 'delete' && (
        <Dialog title="Delete this session?" onClose={() => setSheet(null)}>
          <p>The check-in link stops working. This cannot be undone.</p>
          {sheetError && (
            <p className="field__error" role="alert">
              {sheetError}
            </p>
          )}
          <div className="dialog__actions">
            <Button
              variant="dark"
              size="large"
              block
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  await deleteSession(sessionId);
                  notify('Session deleted', 'info');
                  navigate('/sessions');
                }, 'The session could not be deleted.')
              }
            >
              Delete session
            </Button>
            <Button variant="secondary" size="large" block onClick={() => setSheet(null)}>
              Cancel
            </Button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
