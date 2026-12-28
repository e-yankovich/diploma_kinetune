import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { AppStateProvider } from '../state/AppStateProvider';
import { Layout } from './Layout';
import { parentPath } from './navigation';

function renderShell(path: string, inner = false) {
  return render(
    <AppStateProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<Layout inner={inner} />}>
            <Route path="*" element={<p>page content</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </AppStateProvider>,
  );
}

describe('Layout', () => {
  it('shows the main sections in the top navigation and in the tab bar', () => {
    renderShell('/plans');
    const navs = screen.getAllByRole('navigation', { name: 'Main navigation' });
    expect(navs).toHaveLength(2);
    for (const nav of navs) {
      const labels = within(nav)
        .getAllByRole('link')
        .map((link) => link.textContent);
      expect(labels).toEqual(['Sessions', 'Plans', 'Library', 'Rules']);
      expect(within(nav).getByRole('link', { name: 'Plans' })).toHaveAttribute(
        'aria-current',
        'page',
      );
    }
    expect(screen.getByRole('link', { name: 'Settings' })).toHaveAttribute('href', '/settings');
  });

  it('marks Library as active on the families page and the exercise card', () => {
    renderShell('/library/exercises/7', true);
    const [topNav] = screen.getAllByRole('navigation', { name: 'Main navigation' });
    expect(within(topNav).getByRole('link', { name: 'Library' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });

  it('has no tab bar on inner screens, but a Back button', () => {
    renderShell('/settings', true);
    expect(screen.getAllByRole('navigation', { name: 'Main navigation' })).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Back' })).toBeInTheDocument();
  });

  it('Back goes to the previous page of the app', async () => {
    render(
      <AppStateProvider>
        <MemoryRouter
          initialEntries={['/library/exercises', '/library/exercises/7']}
          initialIndex={1}
        >
          <Routes>
            <Route path="/library/exercises" element={<p>list page</p>} />
            <Route element={<Layout inner />}>
              <Route path="/library/exercises/:id" element={<p>card page</p>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </AppStateProvider>,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect(screen.getByText('list page')).toBeInTheDocument();
  });

  it('Back goes to the parent screen when the page was opened directly', async () => {
    render(
      <AppStateProvider>
        <MemoryRouter initialEntries={['/about']}>
          <Routes>
            <Route path="/settings" element={<p>settings page</p>} />
            <Route element={<Layout inner />}>
              <Route path="/about" element={<p>about page</p>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </AppStateProvider>,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect(screen.getByText('settings page')).toBeInTheDocument();
  });
});

describe('parentPath', () => {
  it('knows the parent of each inner screen', () => {
    expect(parentPath('/library/exercises/12')).toBe('/library/exercises');
    expect(parentPath('/about')).toBe('/settings');
    expect(parentPath('/plans/4')).toBe('/plans');
    expect(parentPath('/plans/new')).toBe('/plans');
    expect(parentPath('/settings')).toBe('/sessions');
    expect(parentPath('/sessions/4/class')).toBe('/sessions/4');
    expect(parentPath('/sessions/4')).toBe('/sessions');
  });
});
