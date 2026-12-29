import { describe, expect, it } from 'vitest';
import { tidy } from './tidy';

const shown = (text: string) => tidy(text).replace(/\u00a0/g, '_');

describe('tidy', () => {
  it('keeps short words with the next word and the last two words together', () => {
    expect(shown('You have already checked in')).toBe('You have already checked_in');
    expect(shown('Check the link or scan it')).toBe('Check the_link or_scan_it');
    expect(shown('Ответы больше не принимаются. Увидимся в зале!')).toBe(
      'Ответы больше не_принимаются. Увидимся в_зале!',
    );
    expect(shown('Браузер помнит и не в счёт это')).toBe('Браузер помнит и_не_в_счёт_это');
  });

  it('leaves short texts as they are', () => {
    expect(tidy('Как вы сегодня?')).toBe('Как вы сегодня?');
  });
});
