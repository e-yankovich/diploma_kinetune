// Data hooks of the sessions screens.
import { useCallback, useEffect, useState } from 'react';
import { PAGE_SIZE } from '../api/exercises';
import { getCheckinCount, listSessions } from '../api/sessions';
import type { SessionScope, SessionStatus, SessionSummary } from '../types/api';
import { usePagedList, type PagedList } from './usePagedList';

/** Upcoming (soonest first) or past sessions (latest first), 20 at a time. */
export function useSessions(scope: SessionScope, reloadKey = 0): PagedList<SessionSummary> {
  const load = useCallback(
    (offset: number) => listSessions(scope, { limit: PAGE_SIZE, offset }),
    [scope],
  );
  return usePagedList(load, `${scope}#${reloadKey}`);
}

/** Polling interval of the live counter (decided 10 Dec 2026: polling, not SSE). */
export const CHECKIN_POLL_MS = 5_000;

export interface LiveCount {
  count: number;
  status: SessionStatus;
}

/**
 * The live number of check-ins of an open session: asks every 5 s while the
 * tab is visible, at once when it becomes visible again, and stops when the
 * check-in is no longer open. A failed request keeps the last number (the next
 * one tries again).
 */
export function useCheckinCount(
  sessionId: number,
  initialCount: number,
  initialStatus: SessionStatus,
  enabled = true,
): LiveCount {
  const [live, setLive] = useState<LiveCount>({ count: initialCount, status: initialStatus });
  const [base, setBase] = useState<LiveCount>(live);

  // the session was (re)loaded, e.g. after closing the check-in: start from its numbers
  // at once, in the same render (no flash of the old number)
  if (base.count !== initialCount || base.status !== initialStatus) {
    const next = { count: initialCount, status: initialStatus };
    setBase(next);
    setLive(next);
  }

  const polling = enabled && live.status === 'open';
  useEffect(() => {
    if (!polling) return undefined;
    let cancelled = false;
    const poll = () => {
      if (document.visibilityState !== 'visible') return;
      getCheckinCount(sessionId)
        .then((next) => {
          if (!cancelled) setLive(next);
        })
        .catch(() => {
          // keep the last number; the next tick tries again
        });
    };
    const timer = window.setInterval(poll, CHECKIN_POLL_MS);
    const onVisible = () => {
      if (document.visibilityState === 'visible') poll();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [sessionId, polling]);

  return live;
}
