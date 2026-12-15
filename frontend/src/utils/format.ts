// Display labels for API codes (one place, no magic strings in components).
import type { ExerciseMode, LoadLevel, StartingPose } from '../types/api';

export function humanize(code: string): string {
  const text = code.replace(/_/g, ' ');
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export const MODE_LABEL: Record<ExerciseMode, string> = {
  dynamic: 'Dynamic',
  static: 'Static',
  stato_dynamic: 'Stato-dynamic',
};

export function poseLabel(pose: StartingPose): string {
  return humanize(pose);
}

export const LOAD_LABEL: Record<LoadLevel, string> = { low: 'Low', medium: 'Medium', high: 'High' };

export const DIFFICULTY_LABEL: Record<number, string> = { 1: 'Easy', 2: 'Medium', 3: 'Hard' };

// ---- plans: counts, durations, dates ----

/** "1 exercise", "16 exercises"; irregular forms: plural(2, 'class', 'classes') */
export function plural(n: number, word: string, many = `${word}s`): string {
  return `${n} ${n === 1 ? word : many}`;
}

/** Calculated plan duration in whole minutes: "45 min" (an empty plan: "0 min"). */
export function formatMinutes(seconds: number): string {
  return `${Math.round(seconds / 60)} min`;
}

/** All dates are shown in the studio's time zone (the same constant as in the backend). */
export const STUDIO_TIME_ZONE = 'Europe/Vilnius';

function dayParts(date: Date) {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: STUDIO_TIME_ZONE,
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).formatToParts(date);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? '';
  return { weekday: get('weekday'), day: get('day'), month: get('month'), year: get('year') };
}

/** "Tue, 15 Dec" (the design's date format; the year only when it is not this year). */
export function formatDay(iso: string, now: Date = new Date()): string {
  const d = dayParts(new Date(iso));
  const text = `${d.weekday}, ${d.day} ${d.month}`;
  return d.year === dayParts(now).year ? text : `${text} ${d.year}`;
}

/** Calendar day number in the studio time zone, to count whole days between dates. */
function dayNumber(date: Date): number {
  const [y, m, d] = new Intl.DateTimeFormat('en-CA', { timeZone: STUDIO_TIME_ZONE })
    .format(date)
    .split('-')
    .map(Number);
  return Date.UTC(y, m - 1, d) / 86_400_000;
}

/** "edited today", "edited yesterday", "edited 3 days ago", "edited Tue, 1 Dec" (a week or more). */
export function formatEdited(iso: string, now: Date = new Date()): string {
  const days = dayNumber(now) - dayNumber(new Date(iso));
  if (days <= 0) return 'edited today';
  if (days === 1) return 'edited yesterday';
  if (days < 7) return `edited ${days} days ago`;
  return `edited ${formatDay(iso, now)}`;
}
