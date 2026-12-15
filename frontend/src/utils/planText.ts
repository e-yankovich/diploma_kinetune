// Texts of a plan in the plans list (Figma "3 · Plans list").
import type { PlanSummary } from '../types/api';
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
