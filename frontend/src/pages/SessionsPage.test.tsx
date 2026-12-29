// Integration: sessions home + session form + plan picker + API client, with fetch stubbed.
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CHECKIN_POLL_MS } from '../hooks/useSessions';
import { pageOf, planDetail, plans, sessionDetail, sessionSummary } from '../test/fixtures';
import { jsonResponse, mockFetch, renderAt } from '../test/utils';
import { studioInputs } from '../utils/sessionTime';
import { SessionsPage } from './SessionsPage';

const next = sessionSummary({
  id: 2,
  group_name: 'Lunch break group',
  display_status: 'checkin_open',
  checkin_count: 5,
});
const later = sessionSummary({ id: 4, group_name: 'Saturday open' });
const done = sessionSummary({
  id: 1,
  group_name: 'Tuesday evening',
  status: 'done',
  display_status: 'completed',
  starts_at: '2026-12-01T17:00:00Z',
  ends_at: '2026-12-01T17:45:00Z',
});
const ready = plans.filter((p) => p.status === 'reviewed');

function api(extra: Parameters<typeof mockFetch>[0] = []) {
  return mockFetch([
    ...extra,
    [/GET \/api\/v1\/sessions\?scope=upcoming&limit=1&/, () => jsonResponse(pageOf([next], 2, 1))],
    [/GET \/api\/v1\/sessions\?scope=upcoming/, () => jsonResponse(pageOf([next, later]))],
    [/GET \/api\/v1\/sessions\?scope=past/, () => jsonResponse(pageOf([done]))],
    [/GET \/api\/v1\/sessions\/groups/, () => jsonResponse(['Tuesday evening', 'Morning group'])],
    [
      /GET \/api\/v1\/plans\?sort=recently_used&schedulable=true/,
      () => jsonResponse(pageOf([plans[0]])),
    ],
    [/GET \/api\/v1\/plans\?.*schedulable=true/, () => jsonResponse(pageOf(ready))],
  ]);
}

describe('SessionsPage', () => {
  afterEach(() => vi.useRealTimers());

  it('shows the next session with its actions and the other sessions in the list', async () => {
    api();
    renderAt('/sessions', '/sessions', <SessionsPage />);

    const card = within(await screen.findByRole('region', { name: 'Lunch break group' }));
    expect(card.getByText('Check-in open')).toBeInTheDocument();
    expect(card.getByText(/5 check-ins so far/)).toBeInTheDocument();
    expect(card.getByRole('link', { name: 'Show QR' })).toHaveAttribute('href', '/sessions/2/qr');
    expect(card.getByRole('link', { name: 'Close check-in' })).toHaveAttribute(
      'href',
      '/sessions/2?close=1',
    );

    const table = await screen.findByRole('table', { name: 'Upcoming sessions' });
    const rows = within(table).getAllByRole('row');
    expect(rows).toHaveLength(2); // header + Saturday open (the next session is the card)
    expect(
      within(rows[1]).getByRole('link', { name: /^Open session: Saturday open/ }),
    ).toHaveAttribute('href', '/sessions/4');
    expect(
      within(rows[1]).getByRole('link', { name: 'Saturday open: group history' }),
    ).toHaveAttribute('href', '/groups?name=Saturday%20open');
    expect(within(rows[1]).getByText('Scheduled')).toBeInTheDocument();
    expect(within(rows[1]).getAllByText('19:00–19:45').length).toBeGreaterThan(0);

    await userEvent.click(screen.getByRole('button', { name: 'Past' }));
    const past = await screen.findByRole('table', { name: 'Past sessions' });
    expect(within(past).getByText('Completed')).toBeInTheDocument();
  });

  it('keeps the number of check-ins live and follows a check-in closed elsewhere', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let live = { count: 6, status: 'open' };
    let current = next;
    api([
      [/\/sessions\/2\/checkins\/count$/, () => jsonResponse(live)],
      [/GET \/api\/v1\/sessions\?scope=upcoming&limit=1&/, () => jsonResponse(pageOf([current]))],
    ]);
    renderAt('/sessions', '/sessions', <SessionsPage />);
    const card = within(await screen.findByRole('region', { name: 'Lunch break group' }));
    expect(card.getByText(/5 check-ins so far/)).toBeInTheDocument();

    await act(() => vi.advanceTimersByTimeAsync(CHECKIN_POLL_MS));
    expect(await card.findByText(/6 check-ins so far/)).toBeInTheDocument();

    live = { count: 7, status: 'closed' };
    current = { ...next, status: 'closed', display_status: 'checkin_closed', checkin_count: 7 };
    await act(() => vi.advanceTimersByTimeAsync(CHECKIN_POLL_MS));
    expect(await screen.findByRole('link', { name: 'Open session' })).toBeInTheDocument();
    expect(screen.getByText(/· 7 check-ins$/)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Close check-in' })).not.toBeInTheDocument();
  });

  it('lists the groups in their own tab, kept in the address', async () => {
    const group = { class_count: 0, last_class_at: null, next_session_at: null };
    api([
      [
        /GET \/api\/v1\/groups\?/,
        () =>
          jsonResponse(
            pageOf([
              {
                group_name: 'Tuesday evening',
                class_count: 6,
                last_class_at: '2025-12-02T17:00:00Z',
                next_session_at: '2025-12-09T17:00:00Z',
              },
              { ...group, group_name: 'A & B' },
            ]),
          ),
      ],
    ]);
    const { unmount } = renderAt('/sessions', '/sessions', <SessionsPage />);
    await userEvent.click(screen.getByRole('button', { name: 'Groups' }));
    const list = within(await screen.findByRole('list', { name: 'Groups' }));
    expect(
      list.getByText('6 completed classes · last Tue, 2 Dec 2025 · next Tue, 9 Dec 2025'),
    ).toBeInTheDocument();
    expect(list.getByRole('link', { name: /A & B No completed classes yet/ })).toHaveAttribute(
      'href',
      '/groups?name=A%20%26%20B',
    );
    unmount();

    // opened with the tab in the address (Back from a group)
    renderAt('/sessions?tab=groups', '/sessions', <SessionsPage />);
    expect(await screen.findByRole('list', { name: 'Groups' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Groups' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('shows an empty state and an error of the groups', async () => {
    let fail = true;
    api([
      [
        /GET \/api\/v1\/groups\?/,
        () =>
          fail
            ? jsonResponse({ error: { code: 'service_unavailable', message: 'Down' } }, 503)
            : jsonResponse(pageOf([])),
      ],
    ]);
    renderAt('/sessions?tab=groups', '/sessions', <SessionsPage />);
    expect(await screen.findByText('The groups could not be loaded')).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole('button', { name: /try again|retry/i }));
    expect(await screen.findByText('No groups yet')).toBeInTheDocument();
  });

  it('creates a session: date, time, a recent group, a plan from the picker', async () => {
    const fetchMock = api([
      [/POST \/api\/v1\/sessions$/, () => jsonResponse(sessionDetail({ id: 9 }), 201)],
    ]);
    renderAt('/sessions', '/sessions', <SessionsPage />);
    await userEvent.click(await screen.findByRole('button', { name: /New session/ }));
    const dialog = within(screen.getByRole('dialog', { name: 'New session' }));

    // nothing filled in: every field says what is missing
    await userEvent.click(dialog.getByRole('button', { name: 'Create session' }));
    expect(dialog.getByText('Choose the date.')).toBeInTheDocument();
    expect(dialog.getByText('Enter the group name.')).toBeInTheDocument();
    expect(dialog.getByText('Choose a ready plan.')).toBeInTheDocument();

    const tomorrow = studioInputs(new Date(Date.now() + 86_400_000)).date;
    fireEvent.change(dialog.getByLabelText('Date'), { target: { value: tomorrow } });
    fireEvent.change(dialog.getByLabelText('Start time'), { target: { value: '19:00' } });
    // a new name gets a hint (a typo would split the history); case and spaces do not matter
    await dialog.findByRole('button', { name: 'Morning group' });
    await userEvent.type(dialog.getByLabelText('Group'), 'Tue evening');
    expect(dialog.getByText(/^New group\./)).toBeInTheDocument();
    await userEvent.clear(dialog.getByLabelText('Group'));
    await userEvent.type(dialog.getByLabelText('Group'), 'tuesday EVENING');
    expect(dialog.queryByText(/^New group\./)).not.toBeInTheDocument();
    await userEvent.click(dialog.getByRole('button', { name: 'Morning group' }));
    expect(dialog.getByLabelText('Group')).toHaveValue('Morning group');

    await userEvent.click(dialog.getByRole('button', { name: /Plan Choose a plan/ }));
    const picker = within(screen.getByRole('dialog', { name: 'Choose a plan' }));
    expect(await picker.findByText('Recently used')).toBeInTheDocument();
    expect(
      picker.getByText('Drafts are not listed: finish a plan to schedule it.'),
    ).toBeInTheDocument();
    await userEvent.click(picker.getAllByRole('button', { name: /Ankles and calves/ })[0]);

    const form = within(screen.getByRole('dialog', { name: 'New session' }));
    expect(form.getByText(/19:00–19:08 \(8 min\)/)).toBeInTheDocument();
    await userEvent.click(form.getByRole('button', { name: 'Create session' }));

    expect(await screen.findByText('other page')).toBeInTheDocument(); // the new session page
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST');
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({
      plan_id: 6,
      group_name: 'Morning group',
      starts_at: `${tomorrow}T19:00:00+02:00`,
    });
  });

  it('shows an error of the API next to its field', async () => {
    api([
      [
        /POST \/api\/v1\/sessions$/,
        () =>
          jsonResponse(
            {
              error: {
                code: 'validation_error',
                message: 'Invalid request',
                details: [
                  { location: 'body.starts_at', message: 'The date must not be in the past' },
                ],
              },
            },
            422,
          ),
      ],
      [
        /GET \/api\/v1\/plans\/6$/,
        () => jsonResponse(planDetail({ id: 6, title: 'Ankles and calves', status: 'reviewed' })),
      ],
    ]);
    // "Schedule" on a plan: the form opens with the plan chosen
    renderAt('/sessions?new=1&plan=6', '/sessions', <SessionsPage />);
    const dialog = within(await screen.findByRole('dialog', { name: 'New session' }));
    expect(dialog.getByText('Ankles and calves')).toBeInTheDocument();

    const tomorrow = studioInputs(new Date(Date.now() + 86_400_000)).date;
    fireEvent.change(dialog.getByLabelText('Date'), { target: { value: tomorrow } });
    fireEvent.change(dialog.getByLabelText('Start time'), { target: { value: '10:00' } });
    await userEvent.type(dialog.getByLabelText('Group'), 'Weekend flow');
    await userEvent.click(dialog.getByRole('button', { name: 'Create session' }));
    await waitFor(() =>
      expect(dialog.getByText('The date must not be in the past')).toBeInTheDocument(),
    );
  });
});
