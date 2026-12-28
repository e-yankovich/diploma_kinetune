// Integration: class view + Finish class + API client, with fetch stubbed.
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { classPlan, sessionDetail } from '../test/fixtures';
import { jsonResponse, mockFetch, renderAt } from '../test/utils';
import { ClassViewPage } from './ClassViewPage';

const ROUTE = '/sessions/:id/class';
const ready = sessionDetail({
  status: 'reviewed',
  display_status: 'ready',
  checkin_count: 7,
  participants_present: 8,
});
const done = { ...ready, status: 'done' as const, display_status: 'completed' as const };

describe('ClassViewPage', () => {
  it('shows the class plan with the decisions and no participant data', async () => {
    mockFetch([
      [/\/sessions\/4\/plan$/, () => jsonResponse(classPlan())],
      [/\/sessions\/4$/, () => jsonResponse(ready)],
    ]);
    renderAt('/sessions/4/class', ROUTE, <ClassViewPage />);

    expect(
      await screen.findByRole('heading', { name: 'Tuesday evening', level: 1 }),
    ).toBeInTheDocument();
    expect(screen.getByText('Tue, 22 Dec · 19:00–19:45')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: '‹ Session' })).toHaveAttribute('href', '/sessions/4');
    expect(screen.getByRole('heading', { name: 'Warm-up' })).toBeInTheDocument();

    // an accepted alternative: both versions in one group, N.1 and N.2
    expect(screen.getByText(/Two versions · show both to the group/)).toBeInTheDocument();
    expect(screen.getByText('1.1')).toBeInTheDocument();
    expect(screen.getByText('1.2')).toBeInTheDocument();
    expect(screen.getByText('10 reps · 40 s · Alternating')).toBeInTheDocument();
    // a replacement simply takes the place of the original, on both sides
    expect(screen.getAllByText('Supine Hamstring Stretch – Static')).toHaveLength(2);
    expect(screen.getByText('5 reps · 1 min 15 s · Left')).toBeInTheDocument();
    expect(screen.queryByText(/Half Split/)).not.toBeInTheDocument();
    // an accepted warning: the advice
    expect(screen.getByText('Fewer reps, smaller range, slower pace')).toBeInTheDocument();
    // no counts of the check-in
    expect(screen.queryByText(/of 8/)).not.toBeInTheDocument();
    expect(
      screen.getByText('If you don’t, it finishes automatically at 20:00'),
    ).toBeInTheDocument();
  });

  it('finishes a ready class after the confirmation', async () => {
    const fetchMock = mockFetch([
      [/POST \/api\/v1\/sessions\/4\/finish$/, () => jsonResponse(done)],
      [/\/sessions\/4\/plan$/, () => jsonResponse(classPlan())],
      [/\/sessions\/4$/, () => jsonResponse(ready)],
    ]);
    renderAt('/sessions/4/class', ROUTE, <ClassViewPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Finish class' }));
    const sheet = within(screen.getByRole('dialog', { name: 'Finish this class?' }));
    expect(sheet.getByText(/You can’t undo this/)).toBeInTheDocument();
    await userEvent.click(sheet.getByRole('button', { name: 'Keep going' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Finish class' }));
    await userEvent.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Finish class' }),
    );
    expect(await screen.findByRole('heading', { name: 'Class completed' })).toBeInTheDocument();
    expect(screen.getByText('Completed')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Back to sessions' })).toHaveAttribute(
      'href',
      '/sessions',
    );
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST');
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({});
  });

  it('asks how many people came when nobody checked in', async () => {
    const open = sessionDetail({ display_status: 'checkin_open', checkin_count: 0 });
    const fetchMock = mockFetch([
      [/POST \/api\/v1\/sessions\/4\/finish$/, () => jsonResponse({ ...done, checkin_count: 0 })],
      [/\/sessions\/4\/plan$/, () => jsonResponse(classPlan({ status: 'open' }))],
      [/\/sessions\/4$/, () => jsonResponse(open)],
    ]);
    renderAt('/sessions/4/class', ROUTE, <ClassViewPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Finish class' }));
    const sheet = within(screen.getByRole('dialog', { name: 'How many people came?' }));
    await userEvent.click(sheet.getByRole('button', { name: 'One more' }));
    await userEvent.click(sheet.getByRole('button', { name: 'Finish class' }));
    expect(await screen.findByRole('heading', { name: 'Class completed' })).toBeInTheDocument();
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST');
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({ participants_present: 2 });
  });

  it('sends the coach to the preparation while it is not finished', async () => {
    const closed = sessionDetail({
      status: 'closed',
      display_status: 'checkin_closed',
      checkin_count: 7,
      participants_present: 8,
    });
    mockFetch([
      [/\/sessions\/4\/plan$/, () => jsonResponse(classPlan({ status: 'closed' }))],
      [/\/sessions\/4$/, () => jsonResponse(closed)],
    ]);
    renderAt('/sessions/4/class', ROUTE, <ClassViewPage />);
    expect(
      await screen.findByText(/Finish the preparation before you finish the class/),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Finish class' })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open the session' })).toHaveAttribute(
      'href',
      '/sessions/4',
    );
  });

  it('shows a completed class read only', async () => {
    mockFetch([
      [/\/sessions\/4\/plan$/, () => jsonResponse(classPlan({ status: 'done' }))],
      [/\/sessions\/4$/, () => jsonResponse(done)],
    ]);
    renderAt('/sessions/4/class', ROUTE, <ClassViewPage />);
    expect(await screen.findByText('Completed')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Finish class' })).not.toBeInTheDocument();
  });

  it('shows the reason when the class cannot be finished', async () => {
    mockFetch([
      [
        /POST \/api\/v1\/sessions\/4\/finish$/,
        () =>
          jsonResponse(
            {
              error: {
                code: 'session_not_editable',
                message: 'Session 4 is already completed',
              },
            },
            409,
          ),
      ],
      [/\/sessions\/4\/plan$/, () => jsonResponse(classPlan())],
      [/\/sessions\/4$/, () => jsonResponse(ready)],
    ]);
    renderAt('/sessions/4/class', ROUTE, <ClassViewPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Finish class' }));
    await userEvent.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Finish class' }),
    );
    expect(await screen.findByRole('alert')).toHaveTextContent('Session 4 is already completed');
  });

  it('says when the session does not exist', async () => {
    mockFetch([
      [
        /\/sessions\/9\/plan$/,
        () => jsonResponse({ error: { code: 'not_found', message: 'x' } }, 404),
      ],
      [/\/sessions\/9$/, () => jsonResponse({ error: { code: 'not_found', message: 'x' } }, 404)],
    ]);
    renderAt('/sessions/9/class', ROUTE, <ClassViewPage />);
    expect(await screen.findByText('Session not found')).toBeInTheDocument();
  });
});
