import { render, screen as page } from '@testing-library/react';
import { Suspense } from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { screen } from './screen';

afterEach(() => window.history.replaceState(null, '', '/'));

it('requests the opened screen at once and the others when they are shown', async () => {
  window.history.replaceState(null, '', '/sessions/4');
  const opened = vi.fn().mockResolvedValue(() => <p>Session</p>);
  const other = vi.fn().mockResolvedValue(() => <p>Plans</p>);
  screen('/sessions/:id', opened);
  const Plans = screen('/plans', other);
  expect(opened).toHaveBeenCalledTimes(1);
  expect(other).not.toHaveBeenCalled();
  render(
    <Suspense fallback={null}>
      <Plans />
    </Suspense>,
  );
  expect(await page.findByText('Plans')).toBeInTheDocument();
});
