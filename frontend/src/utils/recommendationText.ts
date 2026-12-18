// Texts of the recommendation cards on the preparation screen (Figma "9 · Prepare
// for class"). No rule codes: the tag and the explanation name the rule by its
// meaning (decided 10 Dec 2026).
import type { FactorCount, RecommendationCard } from '../types/api';
import { plural } from './format';

export type CardKind = 'replacement' | 'alternative' | 'warning';

export function cardKind(card: RecommendationCard): CardKind {
  if (card.is_warning) return 'warning';
  return card.form;
}

export const KIND_TAG: Record<CardKind, string> = {
  replacement: 'Replacement for everyone',
  alternative: 'Alternative',
  warning: 'Keep in mind',
};

function factorName(f: FactorCount): string {
  if (f.factor === 'discomfort') return f.body_area_name ?? 'Discomfort';
  return f.factor === 'low_energy' ? 'Low energy' : 'Poor sleep';
}

/** One factor of the trigger line: "Pelvis and hips · 4 of 8". */
export function factorText(f: FactorCount, base: number): string {
  return `${factorName(f)} · ${f.count} of ${base}`;
}

/** The trigger line: every factor, joined with commas. */
export function triggerText(card: RecommendationCard, base: number): string {
  return card.factors.map((f) => factorText(f, base)).join(', ');
}

/** "10 reps", or for a left/right pair "10 reps each side" / "8 reps left, 9 right". */
export function repsText(reps: number, pairReps: number | null): string {
  if (pairReps === null) return plural(reps, 'rep');
  if (pairReps === reps) return `${plural(reps, 'rep')} each side`;
  return `${plural(reps, 'rep')} left, ${pairReps} right`;
}

/** The decision of a collapsed card: warnings say "Got it" / "Skipped". */
export function decisionText(card: RecommendationCard): string {
  if (card.decision === null) return '';
  if (card.is_warning) return card.decision === 'accepted' ? 'Got it' : 'Skipped';
  return card.decision === 'accepted' ? 'Accepted' : 'Declined';
}

/** The buttons: "Decline" / "Accept", on a warning "Skip" / "Got it". */
export function decisionButtons(card: RecommendationCard): { decline: string; accept: string } {
  return card.is_warning
    ? { decline: 'Skip', accept: 'Got it' }
    : { decline: 'Decline', accept: 'Accept' };
}

/** "Decide on all 4 recommendations to continue" while any card is undecided. */
export function undecidedHint(cards: RecommendationCard[]): string | null {
  const open = cards.filter((c) => c.decision === null).length;
  if (open === 0) return null;
  return cards.length === 1
    ? 'Decide on the recommendation to continue'
    : `Decide on all ${cards.length} recommendations to continue`;
}
