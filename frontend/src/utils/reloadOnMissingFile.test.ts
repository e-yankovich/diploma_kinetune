import { beforeEach, expect, it, vi } from 'vitest';
import { reloadOnMissingFile } from './reloadOnMissingFile';

beforeEach(() => sessionStorage.clear());

it('loads the page again once when the file of a screen is missing', () => {
  const reload = vi.fn();
  reloadOnMissingFile(reload);
  window.dispatchEvent(new Event('vite:preloadError'));
  window.dispatchEvent(new Event('vite:preloadError'));
  expect(reload).toHaveBeenCalledTimes(1);
});
