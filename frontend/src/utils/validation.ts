// Validation rules of the filter form (the API accepts 2–100 characters).
export const SEARCH_MIN = 2;
export const SEARCH_MAX = 100;
/** The search applies this long after the last key press. */
export const SEARCH_DELAY_MS = 300;

export function validateSearch(q: string): string | null {
  const text = q.trim();
  if (text.length === 0) return null;
  if (text.length < SEARCH_MIN) return `Enter at least ${SEARCH_MIN} characters.`;
  if (text.length > SEARCH_MAX) return `Use at most ${SEARCH_MAX} characters.`;
  return null;
}

// ---- session form (the API: group 1–80 characters, participants present 1–200) ----
export const GROUP_MAX = 80;
export const PRESENT_MIN = 1;
export const PRESENT_MAX = 200;

export function validateGroup(text: string): string | null {
  const name = text.trim();
  if (name.length === 0) return 'Enter the group name.';
  if (name.length > GROUP_MAX) return `Use at most ${GROUP_MAX} characters.`;
  return null;
}

/** Date "YYYY-MM-DD" of the session: required and not before today (studio time). */
export function validateSessionDate(date: string, today: string): string | null {
  if (!date) return 'Choose the date.';
  if (date < today) return 'The date must not be in the past.';
  return null;
}

export function validateSessionTime(time: string): string | null {
  return /^\d{2}:\d{2}$/.test(time) ? null : 'Choose the start time.';
}

export function validatePresent(value: number): string | null {
  if (!Number.isInteger(value) || value < PRESENT_MIN || value > PRESENT_MAX)
    return `Enter a number from ${PRESENT_MIN} to ${PRESENT_MAX}.`;
  return null;
}
