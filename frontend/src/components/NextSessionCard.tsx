// "Next session" card on the sessions home (Figma "5 · Home"): the soonest
// upcoming session with the main action of its status. While the check-in is open
// the number of check-ins is live, as on the session page.
import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useCheckinCount } from '../hooks/useSessions';
import type { SessionSummary } from '../types/api';
import { plural } from '../utils/format';
import { notCompletedHint, whenText } from '../utils/sessionText';
import { SessionStatusChip } from './SessionList';
import { buttonClass } from './buttonClass';

interface Props {
  session: SessionSummary;
  /** the check-in was closed elsewhere (another tab or phone): the card is out of date */
  onStatusChange: () => void;
  now?: Date;
}

export function NextSessionCard({ session, onStatusChange, now }: Props) {
  const open = session.status === 'open';
  const live = useCheckinCount(session.id, session.checkin_count, session.status);
  const changed = live.status !== session.status;
  useEffect(() => {
    if (changed) onStatusChange();
  }, [changed, onStatusChange]);
  const page = `/sessions/${session.id}`;
  return (
    <section className="next-session" aria-labelledby="next-session-title">
      <div className="next-session__text">
        <div className="next-session__top">
          <p className="next-session__label">Next session</p>
          <SessionStatusChip session={session} />
        </div>
        <p className="muted">{whenText(session, now)}</p>
        <h2 id="next-session-title" className="next-session__title">
          <Link to={page}>{session.group_name}</Link>
        </h2>
        <p className="muted">
          {session.plan.title} · {plural(live.count, 'check-in')}
          {open && ' so far'}
        </p>
        {session.display_status === 'not_completed' && (
          <p className="hint">{notCompletedHint(session)}</p>
        )}
      </div>
      <div className="next-session__actions">
        {open ? (
          <>
            <Link to={`${page}/qr`} className={buttonClass({ variant: 'secondary' })}>
              Show QR
            </Link>
            <Link to={`${page}?close=1`} className={buttonClass({ variant: 'dark' })}>
              Close check-in
            </Link>
          </>
        ) : (
          <Link to={page} className={buttonClass({ variant: 'dark' })}>
            Open session
          </Link>
        )}
      </div>
    </section>
  );
}
