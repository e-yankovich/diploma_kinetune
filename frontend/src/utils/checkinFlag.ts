// The browser flag that prevents a second check-in from the same browser
// (LR1, US3.3 AC2). Only "answered" is kept, per check-in link, in localStorage
// of the participant's own browser; nothing of it is sent to the server.
// A browser without storage (e.g. blocked) simply has no flag.
const PREFIX = 'kinetune.checkin.';

export function hasCheckedIn(token: string): boolean {
  try {
    return window.localStorage.getItem(PREFIX + token) === 'sent';
  } catch {
    return false;
  }
}

export function markCheckedIn(token: string): void {
  try {
    window.localStorage.setItem(PREFIX + token, 'sent');
  } catch {
    // no storage: the server still accepts at most 30 answers per session
  }
}

export function readStored(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function store(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // ignore: the choice then lasts only while the page is open
  }
}
