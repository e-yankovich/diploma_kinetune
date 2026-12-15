// Pure helpers of the plan builder (no React): phases, times, the local move
// shown at once while the request runs, the target bar and the warning titles.
import type { Phase, PlanDetail, PlanItem } from '../types/api';

/** Reps of an exercise added from the library (author, 15 Dec 2026: 10 for every exercise). */
export const DEFAULT_REPS = 10;
export const REPS_MIN = 1;
export const REPS_MAX = 200;
export const TITLE_MAX = 120;
/** Title of a plan created before the coach typed one. */
export const UNTITLED = 'Untitled plan';
/** BR8: allowed difference between the calculated duration and the target. */
export const TARGET_TOLERANCE_MIN = 5;
/** Choices of the target duration (the API accepts 1–240 minutes). */
export const TARGET_CHOICES = Array.from({ length: 24 }, (_, i) => (i + 2) * 5); // 10..125

export const PHASE_LABEL: Record<Phase, string> = {
  warm_up: 'Warm-up',
  main: 'Main part',
  cool_down: 'Cool-down',
};

/**
 * Short titles of the plan-check rules, by meaning (no BR codes in the UI;
 * decided 15 Dec 2026). The message under the title comes from the API.
 */
export const RULE_TITLE: Record<number, string> = {
  1: 'Phases in order',
  2: 'Only dynamic exercises in the warm-up',
  3: 'No hard exercises in warm-up or cool-down',
  4: 'Warm up before static stretches',
  5: 'Not too many static exercises',
  6: 'Compensation follows',
  7: 'Both sides covered',
  8: 'Duration close to the target',
};
export const PLAN_CHECK_RULES = [1, 2, 3, 4, 5, 6, 7, 8];

/** Drop target id of a phase (an item can be dropped into an empty phase). */
export function phaseDropId(phase: Phase): string {
  return `phase:${phase}`;
}

export function itemsOf(plan: PlanDetail | null, phase: Phase): PlanItem[] {
  return (plan?.items ?? [])
    .filter((item) => item.phase === phase)
    .sort((a, b) => a.position - b.position);
}

export function phaseSeconds(plan: PlanDetail | null, phase: Phase): number {
  return itemsOf(plan, phase).reduce((sum, item) => sum + item.duration_sec, 0);
}

/** "5:04" (minutes:seconds) */
export function formatClock(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

/**
 * The plan with one item moved to `position` (from 1) of `phase`, positions
 * renumbered without gaps — what the API will answer, shown before it answers.
 */
export function moveLocally(
  plan: PlanDetail,
  itemId: number,
  phase: Phase,
  position: number,
): PlanDetail {
  const moving = plan.items.find((item) => item.id === itemId);
  if (!moving) return plan;
  const others = plan.items.filter((item) => item.id !== itemId);
  const target = others.filter((i) => i.phase === phase).sort((a, b) => a.position - b.position);
  const index = Math.max(0, Math.min(position - 1, target.length));
  target.splice(index, 0, { ...moving, phase });
  const renumbered = new Map<number, PlanItem>();
  target.forEach((item, i) => renumbered.set(item.id, { ...item, position: i + 1 }));
  if (moving.phase !== phase) {
    others
      .filter((i) => i.phase === moving.phase)
      .sort((a, b) => a.position - b.position)
      .forEach((item, i) => renumbered.set(item.id, { ...item, position: i + 1 }));
  }
  const items = plan.items.map((item) => renumbered.get(item.id) ?? item);
  const order: Record<Phase, number> = { warm_up: 0, main: 1, cool_down: 2 };
  items.sort((a, b) => order[a.phase] - order[b.phase] || a.position - b.position);
  return { ...plan, items };
}

export type TargetState =
  | { kind: 'none' }
  | { kind: 'within' }
  | { kind: 'over' | 'under'; minutes: number };

/** How the calculated duration relates to the target (BR8, ±5 minutes). */
export function targetState(durationSec: number, targetMin: number | null): TargetState {
  if (targetMin === null) return { kind: 'none' };
  const diff = durationSec - targetMin * 60;
  if (Math.abs(diff) <= TARGET_TOLERANCE_MIN * 60) return { kind: 'within' };
  return { kind: diff > 0 ? 'over' : 'under', minutes: Math.round(Math.abs(diff) / 60) };
}

/** Reps typed by the coach: a whole number 1–200, or an error text. */
export function validateReps(text: string): string | null {
  if (!/^\d+$/.test(text.trim())) return 'Enter a whole number.';
  const n = Number(text);
  if (n < REPS_MIN || n > REPS_MAX) return `Use ${REPS_MIN}–${REPS_MAX}.`;
  return null;
}
