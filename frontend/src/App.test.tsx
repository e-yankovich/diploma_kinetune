// Routing: the shell with navigation is on every route; "/" opens Sessions;
// unknown URLs show the 404 page.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { App } from './App';
import { AppStateProvider } from './state/AppStateProvider';
import { bodyAreas, exercises, families, pageOf, plans } from './test/fixtures';
import { jsonResponse, mockFetch } from './test/utils';

function renderApp(path: string) {
  return render(
    <AppStateProvider>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </AppStateProvider>,
  );
}

describe('App routes', () => {
  it('opens Sessions from the start address', () => {
    renderApp('/');
    expect(screen.getByRole('heading', { name: 'Sessions', level: 1 })).toBeInTheDocument();
    expect(screen.getByText('This part comes in the next version.')).toBeInTheDocument();
  });

  it('opens the plans list, a plan and New plan (placeholders until the builder)', async () => {
    mockFetch([[/\/plans\?/, () => jsonResponse(pageOf(plans))]]);
    renderApp('/plans');
    expect(screen.getByRole('heading', { name: 'Plans', level: 1 })).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('link', { name: 'Ankles and calves' }));
    expect(screen.getByRole('heading', { name: 'Plan', level: 1 })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Back' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Back' }));
    await userEvent.click(await screen.findByRole('link', { name: /New plan/ }));
    expect(screen.getByRole('heading', { name: 'New plan', level: 1 })).toBeInTheDocument();
  });

  it('opens Settings with the gear and About from Settings', async () => {
    renderApp('/sessions');
    await userEvent.click(screen.getByRole('link', { name: 'Settings' }));
    expect(screen.getByRole('heading', { name: 'Settings', level: 1 })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('link', { name: /About Kinetune/ }));
    expect(screen.getByRole('heading', { name: 'About Kinetune', level: 1 })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'How a class works' })).toBeInTheDocument();
    expect(screen.queryByText(/version \d/i)).not.toBeInTheDocument();
  });

  it('shows the 404 page for an unknown URL', () => {
    renderApp('/no-such-page');
    expect(screen.getByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to the start page' })).toHaveAttribute(
      'href',
      '/sessions',
    );
  });

  it('redirects the old library addresses', async () => {
    mockFetch([
      [/\/families/, () => jsonResponse(families)],
      [/\/body-areas/, () => jsonResponse(bodyAreas)],
      [/\/exercises/, () => jsonResponse(pageOf(exercises))],
    ]);
    renderApp('/exercises');
    expect(await screen.findByText('2 exercises')).toBeInTheDocument();
    const tabs = screen.getByRole('navigation', { name: 'Library' });
    expect(within(tabs).getByRole('link', { name: 'Exercises' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });

  it('opens the families tab of the library', async () => {
    mockFetch([
      [/\/families/, () => jsonResponse(families)],
      [/\/body-areas/, () => jsonResponse(bodyAreas)],
      [/\/exercises/, () => jsonResponse(pageOf(exercises))],
    ]);
    renderApp('/sessions');
    const [topNav] = screen.getAllByRole('navigation', { name: 'Main navigation' });
    await userEvent.click(within(topNav).getByRole('link', { name: 'Library' }));
    const tabs = screen.getByRole('navigation', { name: 'Library' });
    await userEvent.click(within(tabs).getByRole('link', { name: 'Families' }));
    expect(await screen.findByText(families[0].name)).toBeInTheDocument();
    // the families page renders its own header: look the tabs up again
    const newTabs = screen.getByRole('navigation', { name: 'Library' });
    expect(within(newTabs).getByRole('link', { name: 'Families' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });
});
