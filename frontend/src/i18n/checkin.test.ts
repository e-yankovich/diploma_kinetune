import { describe, expect, it } from 'vitest';
import { CHECKIN_TEXT, classLine, LANGUAGES, pickLanguage } from './checkin';

describe('check-in languages', () => {
  it('takes the stored choice first, then the browser language, else English', () => {
    expect(pickLanguage('ru', ['en-US'])).toBe('ru');
    expect(pickLanguage(null, ['ru-RU', 'en'])).toBe('ru');
    expect(pickLanguage(null, ['RU'])).toBe('ru');
    expect(pickLanguage(null, ['lt-LT', 'ru'])).toBe('en'); // only the first browser language
    expect(pickLanguage('de', [])).toBe('en');
  });

  it('has every text in every language', () => {
    const keys = Object.keys(CHECKIN_TEXT.en).sort();
    for (const language of LANGUAGES) {
      expect(Object.keys(CHECKIN_TEXT[language]).sort()).toEqual(keys);
      expect(Object.values(CHECKIN_TEXT[language]).every((text) => text.trim() !== '')).toBe(true);
    }
  });

  it('writes the coach and the class time in the studio time zone and the form language', () => {
    expect(classLine('Laura', '2026-12-22T17:00:00Z', 'en')).toBe('Laura · Tue, 22 Dec · 19:00');
    expect(classLine('Laura', '2026-12-22T17:00:00Z', 'ru')).toMatch(
      /^Laura · вт, 22 дек\.? · 19:00$/,
    );
  });
});
