import { describe, expect, it } from 'vitest';
import { recommendationCards } from '../test/fixtures';
import {
  cardKind,
  decisionButtons,
  decisionText,
  placeNumber,
  repsText,
  shortExplanation,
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
    expect(repsText(1, null, 'both', true)).toBe('1 rep');
    expect(repsText(10, null, 'both', false)).toBe('10 reps · Alternating');
    expect(repsText(2, null, 'right', false)).toBe('2 reps · Right');
    expect(repsText(4, 4, 'left', false)).toBe('4 reps each side');
    expect(repsText(4, 5, 'left', false)).toBe('4 reps left, 5 right');
    expect(repsText(4, 5, 'right', false)).toBe('4 reps right, 5 left');
  });

  it('numbers a pair with both of its places', () => {
    expect(placeNumber(31, null)).toBe('31');
    expect(placeNumber(31, 32)).toBe('31–32');
    expect(placeNumber(3, 6)).toBe('3, 6');
  });

  it('shortens a template explanation to what the card does not show', () => {
    expect(shortExplanation(replacement)).toBe(
      'A gentler version of the same stretch, a lower load on the knee.',
    );
    expect(
      shortExplanation({
        ...alternative,
        explanation: '1 of 8. "B" is offered next to "A" for those who need it: no balance needed.',
      }),
    ).toBe('No balance needed.');
    expect(shortExplanation(warning)).toBe(
      'No suitable substitute was found in the library. Consider fewer repetitions, a smaller amplitude or a slower pace.',
    );
    // unknown or AI texts stay whole
    expect(shortExplanation({ ...replacement, explanation: 'Another text.' })).toBe(
      'Another text.',
    );
    expect(shortExplanation({ ...replacement, explanation_source: 'llm' })).toBe(
      replacement.explanation,
    );
  });

  it('uses "Remind in class" and "Skip" on warnings', () => {
    expect(decisionButtons(replacement)).toEqual({ decline: 'Decline', accept: 'Accept' });
    expect(decisionButtons(warning)).toEqual({ decline: 'Skip', accept: 'Remind in class' });
    expect(decisionText(replacement)).toBe('');
    expect(decisionText({ ...replacement, decision: 'declined' })).toBe('Replacement declined');
    expect(decisionText({ ...alternative, decision: 'declined' })).toBe('Alternative declined');
    expect(decisionText({ ...warning, decision: 'accepted' })).toBe('Reminder on');
    expect(decisionText({ ...warning, decision: 'declined' })).toBe('Reminder skipped');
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
