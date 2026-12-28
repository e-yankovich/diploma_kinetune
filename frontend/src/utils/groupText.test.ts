import { describe, expect, it } from 'vitest';
import { groupPath, sameGroup } from './groupText';

describe('groups', () => {
  it('are the same whatever the case and spaces, in both alphabets', () => {
    expect(sameGroup(' Tuesday  evening', 'tuesday EVENING ')).toBe(true);
    expect(sameGroup('Вторник вечер', 'вторник  Вечер')).toBe(true);
    expect(sameGroup('Tuesday evening', 'Tue evening')).toBe(false);
  });

  it('have a safe address for any name', () => {
    const path = groupPath('A & B / 50% #1');
    expect(new URLSearchParams(path.split('?')[1]).get('name')).toBe('A & B / 50% #1');
  });
});
