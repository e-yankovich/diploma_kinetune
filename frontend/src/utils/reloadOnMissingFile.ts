// After a deployment an open tab still knows the old file names of the screens, so
// opening a screen fails. Vite reports this as "vite:preloadError"; the page is
// loaded again once and gets the new version. If it fails again soon (no
// connection), the error boundary shows its message with "Reload".
const KEY = 'kinetune.reloaded-at';
const PAUSE_MS = 60_000;

export function reloadOnMissingFile(reload: () => void = () => window.location.reload()): void {
  window.addEventListener('vite:preloadError', () => {
    try {
      const last = Number(sessionStorage.getItem(KEY) ?? 0);
      if (Date.now() - last < PAUSE_MS) return;
      sessionStorage.setItem(KEY, String(Date.now()));
    } catch {
      return; // no storage: never risk a reload loop
    }
    reload();
  });
}
