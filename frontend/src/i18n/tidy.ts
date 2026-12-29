// Line breaks of the participant's texts: non-breaking spaces keep a short word
// (preposition, article, conjunction) with the next one and the last two words
// together, so a line does not end with "в" and "in" does not stand alone on the
// last line. The styles ask for even lines too (text-wrap), but older phones do
// not know it.
const NBSP = '\u00a0';

const SHORT_WORDS =
  'в|к|с|и|о|у|на|по|не|за|от|до|из|или|что|где|ещё|a|an|the|to|in|of|or|from|for|only|don’t';
const SHORT = new RegExp(`(^|[\\s«“(])(${SHORT_WORDS}) (?=\\S)`, 'gi');

/** Titles of up to four words stay as they are: they fit one line. */
const MIN_WORDS = 5;

export function tidy(text: string): string {
  if (text.split(' ').length < MIN_WORDS) return text;
  return (
    text
      .replace(SHORT, `$1$2${NBSP}`)
      // again: of two short words in a row the first pass takes only one
      .replace(SHORT, `$1$2${NBSP}`)
      .replace(/ (\S+)$/, `${NBSP}$1`)
  );
}

export function tidyAll<T extends Record<string, string>>(texts: T): T {
  return Object.fromEntries(Object.entries(texts).map(([key, text]) => [key, tidy(text)])) as T;
}
