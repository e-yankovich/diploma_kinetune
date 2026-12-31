// A screen that is loaded on demand. The file of the screen the browser was opened
// with is requested at once, while the login is still being checked.
import { lazy, type ComponentType } from 'react';
import { matchPath } from 'react-router-dom';

export function screen(path: string, load: () => Promise<ComponentType>) {
  // an error is shown by the error boundary when the screen is drawn
  if (matchPath(path, window.location.pathname)) load().catch(() => {});
  return lazy(async () => ({ default: await load() }));
}
