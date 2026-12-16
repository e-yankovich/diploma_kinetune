// /sessions/:id/qr — the check-in QR code full screen (Figma "8 · Check-in QR
// full screen"), for the studio screen or a projector: no navigation. It shows
// only what the group needs: the date and time of the class (no group name:
// participants do not see it), a big QR code, the live number of check-ins and
// the link as text for people without a camera. × (or Escape) goes back to the
// session page.
import { useEffect } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { checkinLink, getSession } from '../api/sessions';
import { QrCode } from '../components/QrCode';
import { StateMessage } from '../components/StateMessage';
import { Toasts } from '../components/Toasts';
import { useAsync } from '../hooks/useAsync';
import { useCheckinCount } from '../hooks/useSessions';
import { checkinsText, startText } from '../utils/sessionText';

export function SessionQrPage() {
  const { id } = useParams();
  const sessionId = Number(id);
  const navigate = useNavigate();
  const loaded = useAsync(() => getSession(sessionId), [sessionId]);
  const session = loaded.data;
  const live = useCheckinCount(
    sessionId,
    session?.checkin_count ?? 0,
    session?.status ?? 'closed',
    Boolean(session),
  );
  const back = `/sessions/${sessionId}`;

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') navigate(back);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [navigate, back]);

  let content;
  if (loaded.error) {
    content = (
      <StateMessage
        kind={loaded.error.status === 404 ? 'empty' : 'error'}
        title={
          loaded.error.status === 404 ? 'Session not found' : 'The session could not be loaded'
        }
        message={loaded.error.userMessage}
        onRetry={loaded.error.status === 404 ? undefined : loaded.reload}
      />
    );
  } else if (!session) {
    content = <p className="muted">Loading…</p>;
  } else if (live.status !== 'open') {
    content = (
      <StateMessage
        title="The check-in is closed"
        message="This class no longer accepts check-ins."
      />
    );
  } else {
    const link = checkinLink(session.checkin_token);
    content = (
      <div className="qr-screen__content">
        <div className="qr-screen__code">
          <QrCode value={link} label="QR code of the check-in link" />
        </div>
        <div className="qr-screen__text">
          <h1 className="qr-screen__title">Scan to check in</h1>
          <p className="qr-screen__when">{startText(session.starts_at)}</p>
          <p className="muted">
            Point your phone camera at the code. It takes less than a minute and stays anonymous.
          </p>
          <p className="live-count" aria-live="polite">
            <span className="live-count__dot" aria-hidden="true" />
            {checkinsText(live.count)}
          </p>
          <p className="qr-screen__no-camera">No camera? Open the link:</p>
          <p className="link-box">{link}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="qr-screen">
      <Link to={back} className="icon-button qr-screen__close" aria-label="Close full screen">
        <span aria-hidden="true">×</span>
      </Link>
      <main className="qr-screen__main" id="main">
        {content}
      </main>
      <Toasts />
    </div>
  );
}
