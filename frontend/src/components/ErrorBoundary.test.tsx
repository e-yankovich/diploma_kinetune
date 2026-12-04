import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ErrorBoundary } from './ErrorBoundary';

function Broken(): never {
  throw new Error('render failed');
}

describe('ErrorBoundary', () => {
  it('shows a fallback instead of a blank page and logs the error', () => {
    const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
    // React reports the (intended) render error as a window "error" event;
    // without this, jsdom prints it as an uncaught error in the test output
    const silence = (event: ErrorEvent) => event.preventDefault();
    window.addEventListener('error', silence);
    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>,
    );
    window.removeEventListener('error', silence);
    expect(screen.getByRole('alert')).toHaveTextContent('Something went wrong');
    expect(screen.getByRole('button', { name: 'Reload' })).toBeInTheDocument();
    expect(consoleError).toHaveBeenCalledWith('[kinetune] render error', expect.anything());
  });

  it('renders the children when nothing fails', () => {
    render(
      <ErrorBoundary>
        <p>content</p>
      </ErrorBoundary>,
    );
    expect(screen.getByText('content')).toBeInTheDocument();
  });
});
