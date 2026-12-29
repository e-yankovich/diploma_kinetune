import { describe, expect, it } from 'vitest';
import { planDetail, plans } from '../test/fixtures';
import { formatDay, formatEdited, formatMinutes, plural } from './format';
import { factsText, itemFactsText, lockedFactsText, usageText } from './planText';

const NOW = new Date('2026-12-15T20:00:00Z'); // Tue, 15 Dec, 22:00 in Vilnius
const [locked, draft, ready] = plans;

describe('plan texts', () => {
  it('formats counts, minutes and days', () => {
    expect(plural(1, 'exercise')).toBe('1 exercise');
    expect(plural(2, 'class', 'classes')).toBe('2 classes');
    expect(formatMinutes(2388)).toBe('40 min');
    expect(formatMinutes(0)).toBe('0 min');
    expect(formatDay('2026-12-15T17:00:00Z', NOW)).toBe('Tue, 15 Dec');
    expect(formatDay('2025-12-15T17:00:00Z', NOW)).toBe('Mon, 15 Dec 2025');
  });

  it('counts edit days in the studio time zone', () => {
    expect(formatEdited('2026-12-15T06:00:00Z', NOW)).toBe('edited today');
    // 23:30 UTC on 14 Dec is already 15 Dec in Vilnius
    expect(formatEdited('2026-12-14T23:30:00Z', NOW)).toBe('edited today');
    expect(formatEdited('2026-12-14T12:00:00Z', NOW)).toBe('edited yesterday');
    expect(formatEdited('2026-12-13T09:00:00Z', NOW)).toBe('edited 2 days ago');
    expect(formatEdited('2026-12-01T09:00:00Z', NOW)).toBe('edited Tue, 1 Dec');
  });

  it('describes the use of a plan like the design', () => {
    expect(usageText(locked, NOW)).toBe('2 classes');
    expect(usageText(draft, NOW)).toBe('edited 2 days ago');
    expect(usageText(ready, NOW)).toBe('never used');
    expect(factsText(locked, NOW)).toBe('40 min · 18 exercises · last used Tue, 15 Dec');
    expect(factsText(draft, NOW)).toBe('2 min · 2 exercises · edited 2 days ago');
    expect(factsText(ready, NOW)).toBe('8 min · 1 exercise · never used');
  });

  it('describes a locked plan and its items', () => {
    const now = new Date('2026-12-16T10:00:00Z');
    const plan = planDetail({
      used_count: 2,
      last_used_at: '2026-12-15T16:00:00Z',
      duration_sec: 2520,
      item_count: 16,
    });
    expect(lockedFactsText(plan, now)).toBe(
      '42 min · 16 exercises · used in 2 classes, last on Tue, 15 Dec',
    );
    expect(lockedFactsText({ ...plan, used_count: 1, last_used_at: null }, now)).toBe(
      '42 min · 16 exercises · used in 1 class',
    );
    const [warmUp, left] = plan.items;
    expect(itemFactsText(warmUp)).toBe('10 reps × 2 s · Symmetric');
    expect(itemFactsText(left)).toBe('4 reps × 15 s · Left');
    expect(itemFactsText({ ...left, side: 'both' })).toBe('4 reps × 15 s · Alternating');
    expect(itemFactsText({ ...left, reps_count: 1 })).toBe('1 rep × 15 s · Left');
  });
});
