// /sessions — home of the coach UI (Figma "5 · Home · sessions"): "New session",
// the next session with the main action of its status, and the sessions in two
// tabs: Upcoming (soonest first) and Past (latest first), 20 at a time.
// "Schedule" on a plan opens this page with ?new=1&plan=<id>: the form opens
// with the plan chosen.
import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { getPlan } from '../api/plans';
import { createSession, listSessions, type SessionFields } from '../api/sessions';
import { Button } from '../components/Button';
import { NextSessionCard } from '../components/NextSessionCard';
import { PageHeader } from '../components/PageHeader';
import { SessionFormDialog, type FormPlan } from '../components/SessionFormDialog';
import { SessionList } from '../components/SessionList';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { useAsync } from '../hooks/useAsync';
import { useSessions } from '../hooks/useSessions';
import { useAppState } from '../state/appState';
import type { SessionScope } from '../types/api';

const TABS: { value: SessionScope; label: string }[] = [
  { value: 'upcoming', label: 'Upcoming' },
  { value: 'past', label: 'Past' },
];

export function SessionsPage() {
  const navigate = useNavigate();
  const { notify } = useAppState();
  const [search, setSearch] = useSearchParams();
  const [scope, setScope] = useState<SessionScope>('upcoming');
  const [formOpen, setFormOpen] = useState(false);
  const [formPlan, setFormPlan] = useState<FormPlan | null>(null);

  const next = useAsync(() => listSessions('upcoming', { limit: 1, offset: 0 }), []);
  const nextSession = next.data?.items[0] ?? null;
  const sessions = useSessions(scope);

  // ?new=1[&plan=<id>]: open the form, with the plan of "Schedule" chosen
  useEffect(() => {
    if (search.get('new') !== '1') return;
    const planId = Number(search.get('plan'));
    setSearch({}, { replace: true });
    if (Number.isInteger(planId) && planId > 0) {
      getPlan(planId)
        .then((plan) => {
          setFormPlan(plan.status === 'reviewed' ? plan : null);
          setFormOpen(true);
        })
        .catch(() => setFormOpen(true));
    } else {
      setFormPlan(null);
      setFormOpen(true);
    }
  }, [search, setSearch]);

  async function create(fields: Partial<SessionFields>) {
    const created = await createSession(fields as SessionFields);
    notify('Session created', 'info');
    navigate(`/sessions/${created.id}`);
  }

  // the next session is shown as the card above, not again in the list
  const listed =
    scope === 'upcoming' && nextSession
      ? sessions.items.filter((s) => s.id !== nextSession.id)
      : sessions.items;
  const left = sessions.total === null ? 0 : sessions.total - sessions.items.length;

  return (
    <>
      <PageHeader title="Sessions">
        <Button
          variant="dark"
          onClick={() => {
            setFormPlan(null);
            setFormOpen(true);
          }}
        >
          <span aria-hidden="true">+</span> New session
        </Button>
      </PageHeader>

      {nextSession && <NextSessionCard session={nextSession} />}

      <div
        className="segmented segmented--compact sessions-tabs"
        role="group"
        aria-label="Sessions"
      >
        {TABS.map((tab) => (
          <button
            key={tab.value}
            type="button"
            aria-pressed={scope === tab.value}
            className={
              scope === tab.value ? 'segmented__item segmented__item--active' : 'segmented__item'
            }
            onClick={() => setScope(tab.value)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {sessions.loading && <SkeletonRows />}
      {!sessions.loading && sessions.error && (
        <StateMessage
          kind="error"
          title="The sessions could not be loaded"
          message={sessions.error.userMessage}
          onRetry={sessions.reload}
        />
      )}
      {!sessions.loading && !sessions.error && listed.length === 0 && (
        <StateMessage
          title={
            scope === 'upcoming'
              ? nextSession
                ? 'No other sessions planned'
                : 'No sessions planned'
              : 'No past sessions yet'
          }
          message={
            scope === 'upcoming'
              ? 'Plan a class with “New session”: choose the date, the group and a ready plan.'
              : 'Classes appear here after they have ended.'
          }
        />
      )}
      {!sessions.loading && listed.length > 0 && (
        <>
          <SessionList
            sessions={listed}
            caption={scope === 'upcoming' ? 'Upcoming sessions' : 'Past sessions'}
          />
          {sessions.hasMore && (
            <div className="show-more">
              <Button
                variant="secondary"
                disabled={sessions.loadingMore}
                onClick={sessions.loadMore}
              >
                {sessions.loadingMore ? 'Loading…' : `Show more · ${left} left`}
              </Button>
            </div>
          )}
        </>
      )}

      {formOpen && (
        <SessionFormDialog plan={formPlan} onSubmit={create} onClose={() => setFormOpen(false)} />
      )}
    </>
  );
}
