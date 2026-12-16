// Texts of sessions: status labels, the date line, the check-in hint.
import type { ChipTone } from '../components/Chip';
import type { SessionDisplayStatus, SessionSummary } from '../types/api';
import { formatDay, formatMinutes, plural } from './format';
import { formatTime, formatTimeRange, isStudioToday } from './sessionTime';

export const SESSION_STATUS_LABEL: Record<SessionDisplayStatus, string> = {
  scheduled: 'Scheduled',
  checkin_open: 'Check-in open',
  checkin_closed: 'Check-in closed',
  ready: 'Ready to teach',
  completed: 'Completed',
  not_completed: 'Not completed',
};

export const SESSION_STATUS_TONE: Record<SessionDisplayStatus, ChipTone> = {
  scheduled: 'neutral',
  checkin_open: 'accent',
  checkin_closed: 'neutral',
  ready: 'ready',
  completed: 'neutral',
  not_completed: 'medium',
};

/** "Today · 19:00–19:45" or "Tue, 22 Dec · 19:00–19:45" */
export function whenText(session: SessionSummary, now: Date = new Date()): string {
  const day = isStudioToday(session.starts_at, now) ? 'Today' : formatDay(session.starts_at, now);
  return `${day} · ${formatTimeRange(session.starts_at, session.ends_at)}`;
}

/** "Tue, 15 Dec · 19:00" (header of the session page and the full-screen QR) */
export function startText(iso: string, now: Date = new Date()): string {
  return `${formatDay(iso, now)} · ${formatTime(iso)}`;
}

/** "Hips and hamstrings · 45 min" */
export function planLine(session: SessionSummary): string {
  return `${session.plan.title} · ${formatMinutes(session.plan.duration_sec)}`;
}

/** "5 checked in so far" / "Nobody checked in yet" */
export function checkinsText(count: number): string {
  return count === 0 ? 'Nobody checked in yet' : `${plural(count, 'person', 'people')} checked in`;
}

/** What the coach still has to do with a session that ended without being completed. */
export function notCompletedHint(session: SessionSummary): string {
  return session.status === 'open'
    ? 'The class has ended, but the check-in is still open. Close it and enter how many people came.'
    : 'The class has ended. Finish the preparation to complete it.';
}
