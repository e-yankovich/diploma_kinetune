// Integration: plans page + hooks + API client + global state, with fetch stubbed.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { pageOf, plans } from '../test/fixtures';
import { jsonResponse, mockFetch, renderAt } from '../test/utils';
import type { PlanSummary } from '../types/api';
import { PlansPage } from './PlansPage';

const PATH = '/plans';
const FIRST_PAGE = '/api/v1/plans?sort=recently_used&limit=20&offset=0';

function lastUrl(fetchMock: ReturnType<typeof mockFetch>): string {
  const calls = fetchMock.mock.calls;
  return String(calls[calls.length - 1][0]);
}

describe('PlansPage', () => {
  it('lists the plans with status, facts and row actions', async () => {
    const fetchMock = mockFetch([[/\/plans\?/, () => jsonResponse(pageOf(plans))]]);
    renderAt(PATH, PATH, <PlansPage />);

    expect(await screen.findByText('3 plans')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(FIRST_PAGE, expect.anything());
    const rows = screen.getAllByRole('row');
    expect(rows).toHaveLength(4); // header + 3

    const locked = within(rows[1]);
    expect(locked.getByRole('link', { name: 'Hips and hamstrings' })).toHaveAttribute(
      'href',
      '/plans/1',
    );
    expect(locked.getByText('Locked')).toBeInTheDocument();
    expect(locked.getByText('2 classes')).toBeInTheDocument();
    expect(locked.queryByRole('link', { name: /Continue/ })).not.toBeInTheDocument();

    const draft = within(rows[2]);
    expect(draft.getByText('Draft')).toBeInTheDocument();
    expect(
      draft.getByRole('link', { name: 'Continue Shoulders (work in progress)' }),
    ).toHaveAttribute('href', '/plans/4');
    expect(locked.getByRole('link', { name: 'Schedule Hips and hamstrings' })).toHaveAttribute(
      'href',
      '/sessions?new=1&plan=1',
    );
    expect(within(rows[3]).getByText('Ready')).toBeInTheDocument();
    expect(
      within(rows[3]).getByRole('link', { name: 'Schedule Ankles and calves' }),
    ).toBeInTheDocument();
    expect(draft.queryByRole('link', { name: /Schedule/ })).not.toBeInTheDocument();
    expect(within(rows[3]).getByText('never used')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /New plan/ })).toHaveAttribute('href', '/plans/new');
  });

  it('filters by status, searches and sorts, then resets the filters', async () => {
    const fetchMock = mockFetch([[/\/plans\?/, () => jsonResponse(pageOf(plans))]]);
    renderAt(PATH, PATH, <PlansPage />);
    await screen.findByText('3 plans');

    await userEvent.click(screen.getByRole('button', { name: 'Draft' }));
    expect(screen.getByRole('button', { name: 'Draft' })).toHaveAttribute('aria-pressed', 'true');
    await waitFor(() =>
      expect(lastUrl(fetchMock)).toBe(
        '/api/v1/plans?display_status=draft&sort=recently_used&limit=20&offset=0',
      ),
    );

    await userEvent.type(screen.getByLabelText('Search plans by name'), 'hip');
    await waitFor(() =>
      expect(lastUrl(fetchMock)).toBe(
        '/api/v1/plans?q=hip&display_status=draft&sort=recently_used&limit=20&offset=0',
      ),
    );

    await userEvent.selectOptions(screen.getByLabelText('Sort'), 'Name');
    await waitFor(() =>
      expect(lastUrl(fetchMock)).toBe(
        '/api/v1/plans?q=hip&display_status=draft&sort=title&limit=20&offset=0',
      ),
    );
    expect(screen.getByText('Sort: Name')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Reset filters' }));
    await waitFor(() =>
      expect(lastUrl(fetchMock)).toBe('/api/v1/plans?sort=title&limit=20&offset=0'),
    );
    expect(screen.getByLabelText('Search plans by name')).toHaveValue('');
    expect(screen.getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('does not search for one letter', async () => {
    const fetchMock = mockFetch([[/\/plans\?/, () => jsonResponse(pageOf(plans))]]);
    renderAt(PATH, PATH, <PlansPage />);
    await screen.findByText('3 plans');
    await userEvent.type(screen.getByLabelText('Search plans by name'), 'h');
    expect(await screen.findByText('Enter at least 2 characters.')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('shows more plans on request', async () => {
    const many: PlanSummary[] = Array.from({ length: 23 }, (_, i) => ({
      ...plans[2],
      id: 100 + i,
      title: `Plan ${String(i + 1).padStart(2, '0')}`,
    }));
    const fetchMock = mockFetch([
      [
        /\/plans\?/,
        () => {
          const offset = Number(new URL(lastUrl(fetchMock), 'http://x').searchParams.get('offset'));
          return jsonResponse(pageOf(many.slice(offset, offset + 20), many.length, 20, offset));
        },
      ],
    ]);
    renderAt(PATH, PATH, <PlansPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Show more · 3 left' }));
    expect(await screen.findByRole('link', { name: 'Plan 23' })).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(24);
  });

  it('duplicates a plan from the row menu and reloads the list', async () => {
    const fetchMock = mockFetch([
      [
        /\/plans\/1\/copies$/,
        () => jsonResponse({ id: 9, title: 'Hips and hamstrings (copy)' }, 201),
      ],
      [/\/plans\?/, () => jsonResponse(pageOf(plans))],
    ]);
    renderAt(PATH, PATH, <PlansPage />);
    const menu = await screen.findByRole('button', {
      name: 'More actions for Hips and hamstrings',
    });
    await userEvent.click(menu);
    expect(menu).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('menuitem', { name: 'Duplicate' })).toHaveFocus();
    await userEvent.click(screen.getByRole('menuitem', { name: 'Duplicate' }));

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Copy created: Hips and hamstrings (copy)',
    );
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/plans/1/copies',
      expect.objectContaining({ method: 'POST' }),
    );
    await waitFor(() =>
      expect(fetchMock.mock.calls.filter(([url]) => String(url) === FIRST_PAGE)).toHaveLength(2),
    );
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });

  it('closes the row menu with Escape and gives the focus back', async () => {
    mockFetch([[/\/plans\?/, () => jsonResponse(pageOf(plans))]]);
    renderAt(PATH, PATH, <PlansPage />);
    const menu = await screen.findByRole('button', { name: 'More actions for Ankles and calves' });
    await userEvent.click(menu);
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(menu).toHaveFocus();
  });

  it('shows the API message when the copy fails', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    mockFetch([
      [
        /\/copies$/,
        () => jsonResponse({ error: { code: 'not_found', message: 'Plan 1 does not exist' } }, 404),
      ],
      [/\/plans\?/, () => jsonResponse(pageOf(plans))],
    ]);
    renderAt(PATH, PATH, <PlansPage />);
    await userEvent.click(
      await screen.findByRole('button', { name: 'More actions for Hips and hamstrings' }),
    );
    await userEvent.click(screen.getByRole('menuitem', { name: 'Duplicate' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Plan 1 does not exist');
  });

  it('shows the empty states and the error state', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const fetchMock = mockFetch([[/\/plans\?/, () => jsonResponse(pageOf([]))]]);
    const { unmount } = renderAt(PATH, PATH, <PlansPage />);
    expect(await screen.findByText('No plans yet')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Locked' }));
    expect(await screen.findByText('No plans match')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    unmount();

    mockFetch([
      [/\/plans\?/, () => jsonResponse({ error: { code: 'internal_error', message: 'x' } }, 500)],
    ]);
    renderAt(PATH, PATH, <PlansPage />);
    expect(await screen.findByText('The plans could not be loaded')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
  });
});
