import { describe, expect, it } from 'vitest';
import { dateTile, formatTimeRange, isStudioToday, studioInputs, studioIso } from './sessionTime';

describe('studio time (Europe/Vilnius)', () => {
  it('adds the offset of the studio, also in summer time', () => {
    expect(studioIso('2026-12-22', '19:00')).toBe('2026-12-22T19:00:00+02:00');
    expect(studioIso('2027-07-01', '09:30')).toBe('2027-07-01T09:30:00+03:00');
  });

  it('reads a moment back as the values of the date and time fields', () => {
    expect(studioInputs('2026-12-22T17:00:00Z')).toEqual({ date: '2026-12-22', time: '19:00' });
    expect(studioInputs(studioIso('2027-03-29', '07:05'))).toEqual({
      date: '2027-03-29',
      time: '07:05',
    });
  });

  it('formats the time range and the date tile in the studio time zone', () => {
    expect(formatTimeRange('2026-12-22T17:00:00Z', '2026-12-22T17:45:00Z')).toBe('19:00–19:45');
    expect(dateTile('2026-12-22T22:30:00Z')).toEqual({ weekday: 'Wed', day: '23' });
  });

  it('counts "today" by the studio day, not the UTC day', () => {
    const lateEvening = new Date('2026-12-15T22:30:00Z'); // 00:30 on the 16th in Vilnius
    expect(isStudioToday('2026-12-16T08:00:00Z', lateEvening)).toBe(true);
    expect(isStudioToday('2026-12-15T17:00:00Z', lateEvening)).toBe(false);
  });
});
