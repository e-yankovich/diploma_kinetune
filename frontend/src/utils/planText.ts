// Texts of a plan in the plans list (Figma "3 · Plans list").
import type { PlanItem, PlanSummary, Side } from '../types/api';
import { formatDay, formatEdited, formatMinutes, plural } from './format';

/** Under the name on desktop: "2 classes" / "edited today" (draft) / "never used". */
export function usageText(plan: PlanSummary, now: Date): string {
  if (plan.used_count > 0) return plural(plan.used_count, 'class', 'classes');
  if (plan.display_status === 'draft') return formatEdited(plan.updated_at, now);
  return 'never used';
}

/** The card line on mobile: "45 min · 16 exercises · last used Tue, 15 Dec". */
export function factsText(plan: PlanSummary, now: Date): string {
  const last = plan.last_used_at
    ? `last used ${formatDay(plan.last_used_at, now)}`
    : plan.display_status === 'draft'
      ? formatEdited(plan.updated_at, now)
      : 'never used';
  return [formatMinutes(plan.duration_sec), plural(plan.item_count, 'exercise'), last].join(' · ');
}

/** Under the title of a locked plan: "42 min · 16 exercises · used in 2 classes, last on Tue, 15 Dec". */
export function lockedFactsText(plan: PlanSummary, now: Date): string {
  const used = `used in ${plural(plan.used_count, 'class', 'classes')}`;
  const usage = plan.last_used_at ? `${used}, last on ${formatDay(plan.last_used_at, now)}` : used;
  return [formatMinutes(plan.duration_sec), plural(plan.item_count, 'exercise'), usage].join(' · ');
}

const SIDE_TEXT: Record<Side, string> = { both: 'Alternating', left: 'Left', right: 'Right' };

/** One plan item, read-only: "10 reps × 4 s · Symmetric" / "3 reps × 60 s · Left". */
export function itemFactsText(item: PlanItem): string {
  const side = item.exercise.is_symmetric ? 'Symmetric' : SIDE_TEXT[item.side];
  return `${plural(item.reps_count, 'rep')} × ${item.exercise.rep_duration_sec} s · ${side}`;
}

/** "Schedule" on a ready or locked plan: the session form with this plan chosen. */
export function scheduleLink(planId: number): string {
  return `/sessions?new=1&plan=${planId}`;
}
