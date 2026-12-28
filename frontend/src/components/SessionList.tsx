// Sessions as a table (Figma "5 · Home · sessions"): date, time, group, plan,
// status. On small screens each row is a card (date tile, group, time · plan,
// status): one markup, no horizontal scroll. The row opens the session; the
// group name opens the history of the group.
import { Link } from 'react-router-dom';
import type { SessionSummary } from '../types/api';
import { formatDay } from '../utils/format';
import { groupPath } from '../utils/groupText';
import { SESSION_STATUS_LABEL, SESSION_STATUS_TONE, startText } from '../utils/sessionText';
import { dateTile, formatTimeRange } from '../utils/sessionTime';
import { Chip } from './Chip';

export function SessionStatusChip({ session }: { session: SessionSummary }) {
  const status = session.display_status;
  return (
    <Chip tone={SESSION_STATUS_TONE[status]}>
      {status === 'checkin_open' && <span className="chip__dot" aria-hidden="true" />}
      {SESSION_STATUS_LABEL[status]}
    </Chip>
  );
}

interface Props {
  sessions: SessionSummary[];
  caption: string;
  now?: Date;
}

export function SessionList({ sessions, caption, now = new Date() }: Props) {
  return (
    <div className="table-wrap">
      <table className="table session-table">
        <caption className="visually-hidden">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Time</th>
            <th scope="col">Group</th>
            <th scope="col">Plan</th>
            <th scope="col">Status</th>
            <th scope="col">
              <span className="visually-hidden">Open</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {sessions.map((session) => {
            const tile = dateTile(session.starts_at);
            const time = formatTimeRange(session.starts_at, session.ends_at);
            return (
              <tr key={session.id}>
                <td className="session-table__date">
                  {/* covers the row; the group name above it opens the group history */}
                  <Link
                    to={`/sessions/${session.id}`}
                    className="session-table__open"
                    aria-label={`Open session: ${session.group_name}, ${startText(session.starts_at, now)}`}
                  />
                  <span className="session-table__day">{formatDay(session.starts_at, now)}</span>
                  <span className="date-tile" aria-hidden="true">
                    <span>{tile.weekday}</span>
                    <strong>{tile.day}</strong>
                  </span>
                </td>
                <td className="session-table__wide">{time}</td>
                <td className="session-table__group">
                  <Link
                    to={groupPath(session.group_name)}
                    className="session-table__history"
                    aria-label={`${session.group_name}: group history`}
                  >
                    {session.group_name}
                  </Link>
                  <span className="session-table__facts">
                    {time} · {session.plan.title}
                  </span>
                </td>
                <td className="session-table__wide muted">{session.plan.title}</td>
                <td className="session-table__status">
                  <SessionStatusChip session={session} />
                </td>
                <td className="session-table__wide session-table__chevron" aria-hidden="true">
                  ›
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
