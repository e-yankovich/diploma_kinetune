// "Next session" card on the sessions home (Figma "5 · Home"): the soonest
// upcoming session with the main action of its status.
import { Link } from 'react-router-dom';
import type { SessionSummary } from '../types/api';
import { plural } from '../utils/format';
import { notCompletedHint, whenText } from '../utils/sessionText';
import { SessionStatusChip } from './SessionList';
import { buttonClass } from './buttonClass';

export function NextSessionCard({ session, now }: { session: SessionSummary; now?: Date }) {
  const open = session.status === 'open';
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
          {session.plan.title} · {plural(session.checkin_count, 'check-in')}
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
