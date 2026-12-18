import { describe, expect, it } from 'vitest';
import { recommendationCards } from '../test/fixtures';
import {
  cardKind,
  decisionButtons,
  decisionText,
  repsText,
  triggerText,
  undecidedHint,
} from './recommendationText';

const [replacement, warning] = recommendationCards();
const alternative = { ...replacement, form: 'alternative' as const };

describe('recommendation texts', () => {
  it('names the kind of a card; a warning wins over its form', () => {
    expect(cardKind(replacement)).toBe('replacement');
    expect(cardKind(alternative)).toBe('alternative');
    expect(cardKind(warning)).toBe('warning');
  });

  it('lists every factor with its count of the base', () => {
    expect(triggerText(replacement, 8)).toBe('Knee · 4 of 8, Low energy · 2 of 8');
    const sleep = {
      ...warning,
      factors: [
        { factor: 'poor_sleep' as const, body_area_id: null, body_area_name: null, count: 1 },
      ],
    };
    expect(triggerText(sleep, 5)).toBe('Poor sleep · 1 of 5');
  });

  it('writes the reps of one item or of a left/right pair', () => {
    expect(repsText(1, null)).toBe('1 rep');
    expect(repsText(10, null)).toBe('10 reps');
    expect(repsText(4, 4)).toBe('4 reps each side');
    expect(repsText(4, 5)).toBe('4 reps left, 5 right');
  });

  it('uses "Got it" and "Skip" on warnings', () => {
    expect(decisionButtons(replacement)).toEqual({ decline: 'Decline', accept: 'Accept' });
    expect(decisionButtons(warning)).toEqual({ decline: 'Skip', accept: 'Got it' });
    expect(decisionText(replacement)).toBe('');
    expect(decisionText({ ...replacement, decision: 'declined' })).toBe('Declined');
    expect(decisionText({ ...warning, decision: 'accepted' })).toBe('Got it');
    expect(decisionText({ ...warning, decision: 'declined' })).toBe('Skipped');
  });

  it('asks for decisions until every card has one', () => {
    expect(undecidedHint([replacement, warning])).toBe(
      'Decide on all 2 recommendations to continue',
    );
    expect(undecidedHint([warning])).toBe('Decide on the recommendation to continue');
    expect(undecidedHint([{ ...warning, decision: 'accepted' }])).toBeNull();
    expect(undecidedHint([])).toBeNull();
  });
});
