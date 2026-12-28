// /groups?name=<group> — history of a group (US6.2): totals over the completed
// classes, what participants report repeatedly in the latest classes, and the
// classes one by one with the accepted changes. Only counts of the group, never
// a single answer. The history appears after two completed classes (US6.2 AC1).
import { useCallback } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { PAGE_SIZE } from '../api/exercises';
import { getGroupSummary, listGroupSessions } from '../api/groups';
import { Button } from '../components/Button';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { useAsync } from '../hooks/useAsync';
import { usePagedList } from '../hooks/usePagedList';
import type { GroupSession, GroupSummary } from '../types/api';
import { plural } from '../utils/format';
import { changeText, groupFactorKind, groupFactorLabel } from '../utils/groupText';
import { startText, summaryFactors } from '../utils/sessionText';

const MIN_CLASSES = 2;

function RepeatedFactors({ summary }: { summary: GroupSummary }) {
  const base = summary.recent_class_count;
  return (
    <section className="card group-card" aria-labelledby="repeats-title">
      <h2 id="repeats-title" className="card__title">
        What repeats
      </h2>
      {base === 0 ? (
        <p className="muted">No check-ins in these classes yet.</p>
      ) : (
        <>
          <p className="muted">
            In how many of the last {plural(base, 'class', 'classes')} with check-ins someone
            reported it.
          </p>
          {summary.factors.length === 0 ? (
            <p>Nobody reported discomfort, low energy or poor sleep.</p>
          ) : (
            <ul className="checkin-factors">
              {summary.factors.map((factor) => (
                <li key={`${factor.factor}-${factor.body_area_id}`} className="checkin-factor">
                  <span className="checkin-factor__row">
                    <span className="checkin-factor__label">{groupFactorLabel(factor)}</span>
                    <span className="checkin-factor__count">
                      {factor.class_count} of {plural(base, 'class', 'classes')}
                    </span>
                  </span>
                  <span className="checkin-factor__bar" aria-hidden="true">
                    <span
                      className={`checkin-factor__value checkin-factor__value--${groupFactorKind(factor)}`}
                      style={{ width: `${(factor.class_count / base) * 100}%` }}
                    />
                  </span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

function ClassCard({ session }: { session: GroupSession }) {
  const factors = summaryFactors(session);
  return (
    <li className="card group-class">
      <Link to={`/sessions/${session.id}`} className="group-class__link">
        <span>
          <span className="group-class__when">{startText(session.starts_at)}</span>
          <span className="muted">{session.plan.title}</span>
        </span>
        <span aria-hidden="true">›</span>
      </Link>
      <p className="group-class__counts">
        {session.participants_present} present · {session.checkin_count} checked in
      </p>
      {factors.length > 0 && (
        <p>
          <strong>Reported:</strong>{' '}
          {factors.map((f) => `${f.label} ${f.count} of ${session.base_count}`).join(' · ')}
        </p>
      )}
      {session.accepted_changes.length > 0 && (
        <div>
          <strong>Accepted changes</strong>
          <ul className="group-class__changes">
            {session.accepted_changes.map((change, i) => (
              <li key={i}>{changeText(change)}</li>
            ))}
          </ul>
        </div>
      )}
    </li>
  );
}

export function GroupHistoryPage() {
  const [search] = useSearchParams();
  const name = (search.get('name') ?? '').trim();
  if (!name) {
    return (
      <StateMessage
        title="No group chosen"
        message="Open a session and choose “Group history” to see the history of its group."
      />
    );
  }
  return <GroupHistory key={name} name={name} />;
}

function GroupHistory({ name }: { name: string }) {
  const summary = useAsync(() => getGroupSummary(name), [name]);
  const load = useCallback(
    (offset: number) => listGroupSessions(name, { limit: PAGE_SIZE, offset }),
    [name],
  );
  const classes = usePagedList(load, name);

  if (summary.error) {
    return (
      <StateMessage
        kind="error"
        title="The group history could not be loaded"
        message={summary.error.userMessage}
        onRetry={summary.reload}
      />
    );
  }
  if (!summary.data) return <SkeletonRows />;

  const data = summary.data;
  const left = classes.total === null ? 0 : classes.total - classes.items.length;
  return (
    <div className="session-page">
      <Link to="/sessions?tab=groups" className="breadcrumb">
        ‹ Groups
      </Link>
      <header className="session-page__head">
        <p className="muted">Group history</p>
        <h1 className="session-page__title">{data.group_name}</h1>
      </header>

      {data.class_count < MIN_CLASSES ? (
        <StateMessage
          title="Not enough classes yet"
          message={`The history appears after two completed classes. This group has ${data.class_count}.`}
        />
      ) : (
        <>
          <section className="card group-totals" aria-label="Totals">
            <div className="checkin-summary__stat">
              <span className="checkin-summary__value">{data.class_count}</span>
              <span className="checkin-summary__label">classes completed</span>
            </div>
            <div className="checkin-summary__stat">
              <span className="checkin-summary__value">{data.average_present ?? '–'}</span>
              <span className="checkin-summary__label">people on average</span>
            </div>
            <div className="checkin-summary__stat">
              <span className="checkin-summary__value">
                {data.checkin_share === null ? '–' : `${Math.round(data.checkin_share * 100)}%`}
              </span>
              <span className="checkin-summary__label">check in</span>
            </div>
          </section>

          <RepeatedFactors summary={data} />

          <section aria-labelledby="classes-title">
            <h2 id="classes-title" className="card__title">
              Classes
            </h2>
            {classes.loading && <SkeletonRows />}
            {classes.error && (
              <StateMessage
                kind="error"
                title="The classes could not be loaded"
                message={classes.error.userMessage}
                onRetry={classes.reload}
              />
            )}
            {classes.items.length > 0 && (
              <ul className="group-classes">
                {classes.items.map((session) => (
                  <ClassCard key={session.id} session={session} />
                ))}
              </ul>
            )}
            {classes.hasMore && (
              <div className="show-more">
                <Button
                  variant="secondary"
                  disabled={classes.loadingMore}
                  onClick={classes.loadMore}
                >
                  {classes.loadingMore ? 'Loading…' : `Show more · ${left} left`}
                </Button>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
