import { describe, expect, it } from 'vitest';
import { autoFinishText, classFactsText, durationText, sideText } from './classText';

const pigeon = { id: 1, name: 'Pigeon', is_symmetric: false };
const neck = { id: 2, name: 'Neck circles', is_symmetric: true };

describe('class texts', () => {
  it('writes durations in seconds, minutes or both', () => {
    expect(durationText(45)).toBe('45 s');
    expect(durationText(120)).toBe('2 min');
    expect(durationText(75)).toBe('1 min 15 s');
  });

  it('names the side, or "Symmetric"', () => {
    expect(sideText(neck, 'both')).toBe('Symmetric');
    expect(sideText(pigeon, 'both')).toBe('Alternating');
    expect(sideText(pigeon, 'left')).toBe('Left');
    expect(sideText(pigeon, 'right')).toBe('Right');
  });

  it('joins reps, time and side', () => {
    expect(classFactsText(pigeon, 'right', 1, 45)).toBe('1 rep · 45 s · Right');
  });

  it('tells the time of the automatic completion in studio time', () => {
    // planned end 17:45 UTC = 19:45 in Vilnius; + 15 min
    expect(autoFinishText('2026-12-22T17:45:00Z')).toBe(
      'If you don’t, it finishes automatically at 20:00',
    );
  });
});
