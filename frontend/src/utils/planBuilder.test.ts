import { describe, expect, it } from 'vitest';
import { planDetail } from '../test/fixtures';
import {
  durationScale,
  dragAnnouncements,
  dropPlaceText,
  formatClock,
  itemsOf,
  newItemDefaults,
  moveLocally,
  targetState,
  validateReps,
} from './planBuilder';

const ids = (plan: ReturnType<typeof planDetail>, phase: Parameters<typeof itemsOf>[1]) =>
  itemsOf(plan, phase).map((i) => [i.id, i.position]);

describe('plan builder helpers', () => {
  it('formats item and phase times', () => {
    expect(formatClock(304)).toBe('5:04');
    expect(formatClock(40)).toBe('0:40');
  });

  it('moves an item within a phase and renumbers it without gaps', () => {
    const moved = moveLocally(planDetail(), 703, 'main', 1);
    expect(ids(moved, 'main')).toEqual([
      [703, 1],
      [702, 2],
    ]);
  });

  it('moves an item to another phase and closes the gap it leaves', () => {
    const moved = moveLocally(planDetail(), 702, 'cool_down', 1);
    expect(ids(moved, 'main')).toEqual([[703, 1]]);
    expect(ids(moved, 'cool_down')).toEqual([
      [702, 1],
      [704, 2],
    ]);
    expect(moved.items.map((i) => i.id)).toEqual([701, 703, 702, 704]); // class order
    // a position after the end means the end
    expect(ids(moveLocally(planDetail(), 701, 'main', 99), 'main').slice(-1)[0]).toEqual([701, 3]);
  });

  it('compares the duration with the target (±5 minutes)', () => {
    expect(targetState(2400, null)).toEqual({ kind: 'none' });
    expect(targetState(2400, 45)).toEqual({ kind: 'within' });
    expect(targetState(2399, 45)).toEqual({ kind: 'under', minutes: 5 });
    expect(targetState(3600, 45)).toEqual({ kind: 'over', minutes: 15 });
  });

  it('accepts whole reps from 1 to 200', () => {
    expect(validateReps('10')).toBeNull();
    expect(validateReps('0')).toBe('Use 1–200.');
    expect(validateReps('201')).toBe('Use 1–200.');
    expect(validateReps('2.5')).toBe('Enter a whole number.');
    expect(validateReps('')).toBe('Enter a whole number.');
    expect(validateReps('5')).toBeNull();
    expect(validateReps('5', true)).toBe('Even numbers only.');
    expect(validateReps('6', true)).toBeNull();
  });
});

describe('drag-and-drop announcements', () => {
  it('name the exercise and the place instead of ids', () => {
    const plan = planDetail();
    const a = dragAnnouncements(plan);
    expect(a.onDragStart({ active: { id: 703 } })).toBe(
      'Picked up Half Split Hamstring Stretch – Static.',
    );
    expect(a.onDragOver({ active: { id: 703 }, over: { id: 702 } })).toBe(
      'Half Split Hamstring Stretch – Static is over position 1 of the main part.',
    );
    expect(a.onDragEnd({ active: { id: 701 }, over: { id: 'phase:cool_down' } })).toBe(
      'Ankle Circles – Seated was dropped at the end of the cool-down.',
    );
    expect(a.onDragEnd({ active: { id: 701 }, over: null })).toBe(
      'Ankle Circles – Seated was not moved.',
    );
    expect(a.onDragCancel({ active: { id: 704 } })).toBe(
      "Moving Child's Pose – Static was cancelled.",
    );
    expect(dropPlaceText(plan, 999)).toBe('no place');
  });
});

describe('durationScale', () => {
  it('ends 10 minutes after the target and marks the window of ±5 minutes', () => {
    expect(durationScale(5 * 60, 10)).toEqual({
      total: 25,
      target: 50,
      windowStart: 25,
      windowEnd: 75,
    });
  });

  it('ends at the total when the plan is longer', () => {
    const scale = durationScale(40 * 60, 10);
    expect(scale.total).toBe(100);
    expect(scale.target).toBe(25);
  });
});

describe('newItemDefaults', () => {
  it('adds static exercises with 2 reps and the others with 10, held one-sided ones as a left/right pair', () => {
    expect(newItemDefaults({ mode: 'static', is_symmetric: false })).toEqual({
      side: 'left',
      reps_count: 2,
    });
    expect(newItemDefaults({ mode: 'stato_dynamic', is_symmetric: false })).toEqual({
      side: 'left',
      reps_count: 10,
    });
    // dynamic: alternating sides, 10 in total (the side stays the API default)
    expect(newItemDefaults({ mode: 'dynamic', is_symmetric: false })).toEqual({ reps_count: 10 });
    expect(newItemDefaults({ mode: 'static', is_symmetric: true })).toEqual({ reps_count: 2 });
    expect(newItemDefaults({ mode: 'stato_dynamic', is_symmetric: true })).toEqual({
      reps_count: 10,
    });
  });
});
