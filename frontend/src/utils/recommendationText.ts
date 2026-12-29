// Texts of the recommendation cards on the preparation screen (Figma "9 · Prepare
// for class"). No rule codes: the tag and the explanation name the rule by its
// meaning (decided 10 Dec 2026).
import type { FactorCount, RecommendationCard, Side } from '../types/api';
import { SIDE_TEXT } from './classText';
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

/**
 * "10 reps", "10 reps · Left", "10 reps · Alternating" (both sides in turn), or for
 * a left/right pair "10 reps each side" / "8 reps left, 9 right".
 */
export function repsText(
  reps: number,
  pairReps: number | null,
  side: Side,
  isSymmetric: boolean,
): string {
  if (pairReps === null) {
    if (side === 'both' && isSymmetric) return plural(reps, 'rep');
    return `${plural(reps, 'rep')} · ${SIDE_TEXT[side]}`;
  }
  if (pairReps === reps) return `${plural(reps, 'rep')} each side`;
  // the first item of a pair can be either side
  const other = side === 'left' ? 'right' : 'left';
  return `${plural(reps, 'rep')} ${side}, ${pairReps} ${other}`;
}

/** The places of a card in its phase: "31", or "31–32" for a left/right pair. */
export function placeNumber(position: number, pairPosition: number | null): string {
  if (pairPosition === null) return String(position);
  return pairPosition === position + 1
    ? `${position}–${pairPosition}`
    : `${position}, ${pairPosition}`;
}

const REASON_AFTER = ['for the whole group is suggested: ', 'for those who need it: '];

/**
 * The part of a template explanation that the card does not show elsewhere. The API
 * text names the numbers, both exercises and the form too; on the card they are the
 * trigger line, the names and the tag. An AI text or an unknown text stays whole.
 */
export function shortExplanation(card: RecommendationCard): string {
  const text = card.explanation;
  if (card.explanation_source !== 'template') return text;
  if (card.is_warning) {
    const start = `No suitable substitute for "${card.place.exercise.name}" was found in the library (`;
    const end = text.indexOf('). ', start.length);
    if (!text.startsWith(start) || end === -1) return text;
    return `No suitable substitute was found in the library. ${text.slice(end + 3)}`;
  }
  for (const marker of REASON_AFTER) {
    const at = text.lastIndexOf(marker);
    if (at === -1) continue;
    const reason = text.slice(at + marker.length);
    return reason.charAt(0).toUpperCase() + reason.slice(1);
  }
  return text;
}

const DECLINED_TEXT: Record<CardKind, string> = {
  replacement: 'Replacement declined',
  alternative: 'Alternative declined',
  warning: 'Reminder skipped',
};

/**
 * The decision of a collapsed card. A declined card has no coloured tag any more,
 * so its text names what was declined.
 */
export function decisionText(card: RecommendationCard): string {
  if (card.decision === null) return '';
  if (card.decision === 'declined') return DECLINED_TEXT[cardKind(card)];
  return card.is_warning ? 'Reminder on' : 'Accepted';
}

/** The buttons: "Decline" / "Accept", on a warning "Skip" / "Remind in class". */
export function decisionButtons(card: RecommendationCard): { decline: string; accept: string } {
  return card.is_warning
    ? { decline: 'Skip', accept: 'Remind in class' }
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
