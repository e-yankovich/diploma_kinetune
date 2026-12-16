// Dates and times of sessions. The studio has one time zone (Europe/Vilnius,
// the same constant as in the backend); the coach enters and sees times in it,
// whatever the time zone of the device.
import { STUDIO_TIME_ZONE } from './format';

interface Parts {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
}

function studioParts(date: Date): Parts {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: STUDIO_TIME_ZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(date);
  const get = (type: string) => Number(parts.find((p) => p.type === type)?.value ?? 0);
  return {
    year: get('year'),
    month: get('month'),
    day: get('day'),
    hour: get('hour'),
    minute: get('minute'),
  };
}

const pad = (n: number) => String(n).padStart(2, '0');

/** Offset of the studio time zone at a moment, in minutes (Vilnius: +120 in winter, +180 in summer). */
function offsetMinutes(date: Date): number {
  const p = studioParts(date);
  const asUtc = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute);
  return Math.round((asUtc - Math.floor(date.getTime() / 60_000) * 60_000) / 60_000);
}

/**
 * Date "2026-12-22" and time "19:00" in the studio -> "2026-12-22T19:00:00+02:00".
 * The offset is taken at that moment, so summer time is right too.
 */
export function studioIso(date: string, time: string): string {
  const [y, m, d] = date.split('-').map(Number);
  const [hh, mm] = time.split(':').map(Number);
  const guess = new Date(Date.UTC(y, m - 1, d, hh, mm));
  let offset = offsetMinutes(guess);
  offset = offsetMinutes(new Date(guess.getTime() - offset * 60_000));
  const sign = offset >= 0 ? '+' : '-';
  const abs = Math.abs(offset);
  return `${date}T${pad(hh)}:${pad(mm)}:00${sign}${pad(Math.floor(abs / 60))}:${pad(abs % 60)}`;
}

/** The studio date and time of a moment, as the values of <input type="date"> and "time". */
export function studioInputs(iso: string | Date): { date: string; time: string } {
  const p = studioParts(typeof iso === 'string' ? new Date(iso) : iso);
  return {
    date: `${p.year}-${pad(p.month)}-${pad(p.day)}`,
    time: `${pad(p.hour)}:${pad(p.minute)}`,
  };
}

/** "19:00" in the studio. */
export function formatTime(iso: string): string {
  return studioInputs(iso).time;
}

/** "19:00–19:45" */
export function formatTimeRange(startIso: string, endIso: string): string {
  return `${formatTime(startIso)}–${formatTime(endIso)}`;
}

/** true when the moment is on the studio's today. */
export function isStudioToday(iso: string, now: Date = new Date()): boolean {
  return studioInputs(iso).date === studioInputs(now).date;
}

/** Weekday and day number for the date tile of a session card: { weekday: "Tue", day: "22" }. */
export function dateTile(iso: string): { weekday: string; day: string } {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: STUDIO_TIME_ZONE,
    weekday: 'short',
    day: 'numeric',
  }).formatToParts(new Date(iso));
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? '';
  return { weekday: get('weekday'), day: get('day') };
}
