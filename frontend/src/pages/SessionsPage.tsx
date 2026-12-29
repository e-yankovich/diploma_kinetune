// /sessions — home of the coach UI (Figma "5 · Home · sessions"): "New session",
// the next session with the main action of its status, and three tabs: Upcoming
// (soonest first), Past (latest first) and Groups (?tab=…), 20 at a time.
// "Schedule" on a plan opens this page with ?new=1&plan=<id>: the form opens
// with the plan chosen.
import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { getPlan } from '../api/plans';
import { createSession, listSessions, type SessionFields } from '../api/sessions';
import { Button } from '../components/Button';
import { GroupList } from '../components/GroupList';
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

type Tab = SessionScope | 'groups';

const TABS: { value: Tab; label: string }[] = [
  { value: 'upcoming', label: 'Upcoming' },
  { value: 'past', label: 'Past' },
  { value: 'groups', label: 'Groups' },
];

export function SessionsPage() {
  const navigate = useNavigate();
  const { notify } = useAppState();
  const [search, setSearch] = useSearchParams();
  // the tab is in the address, so Back from a session or a group returns to it
  const tab = TABS.find((t) => t.value === search.get('tab'))?.value ?? 'upcoming';
  const scope: SessionScope = tab === 'past' ? 'past' : 'upcoming';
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

      {nextSession && (
        <NextSessionCard key={nextSession.id} session={nextSession} onStatusChange={next.reload} />
      )}

      <div
        className="segmented segmented--compact sessions-tabs"
        role="group"
        aria-label="Sessions"
      >
        {TABS.map(({ value, label }) => (
          <button
            key={value}
            type="button"
            aria-pressed={tab === value}
            className={
              tab === value ? 'segmented__item segmented__item--active' : 'segmented__item'
            }
            onClick={() => setSearch(value === 'upcoming' ? {} : { tab: value }, { replace: true })}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'groups' ? (
        <GroupList />
      ) : (
        <>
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
        </>
      )}

      {formOpen && (
        <SessionFormDialog plan={formPlan} onSubmit={create} onClose={() => setFormOpen(false)} />
      )}
    </>
  );
}
