// Integration: session page + live counter + dialogs + API client, with fetch stubbed.
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CHECKIN_POLL_MS } from '../hooks/useSessions';
import { checkinSummary, sessionDetail } from '../test/fixtures';
import { jsonResponse, mockFetch, renderAt } from '../test/utils';
import { SessionPage } from './SessionPage';
import { SessionQrPage } from './SessionQrPage';

const open = sessionDetail({ display_status: 'checkin_open', checkin_count: 7 });
const ROUTE = '/sessions/:id';

afterEach(() => {
  vi.useRealTimers();
});

describe('SessionPage', () => {
  it('shows the live count, the link with its QR code and the share actions', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let count = 7;
    const fetchMock = mockFetch([
      [
        /\/sessions\/4\/checkins\/count$/,
        () => jsonResponse({ count: (count += 1), status: 'open' }),
      ],
      [/\/sessions\/4$/, () => jsonResponse(open)],
    ]);
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    renderAt('/sessions/4', ROUTE, <SessionPage />);

    expect(
      await screen.findByRole('heading', { name: 'Tuesday evening', level: 1 }),
    ).toBeInTheDocument();
    expect(screen.getByText('Check-in open')).toBeInTheDocument();
    const counter = within(screen.getByRole('region', { name: 'Check-ins' }));
    expect(counter.getByText('7')).toBeInTheDocument();
    expect(counter.getByText('Updates live')).toBeInTheDocument();

    const link = `${window.location.origin}/c/test_session_04_xxxxxxxxxxxxxxxxxxxxxxxxxxx`;
    expect(screen.getByText(link)).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'QR code of the check-in link' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Show QR' })).toHaveAttribute('href', '/sessions/4/qr');
    await userEvent.click(screen.getByRole('button', { name: 'Copy link' }));
    expect(writeText).toHaveBeenCalledWith(link);

    // the counter asks every 5 s
    await act(() => vi.advanceTimersByTimeAsync(CHECKIN_POLL_MS));
    expect(await counter.findByText('8')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/sessions/4/checkins/count', expect.anything());

    // check-ins: the session cannot be deleted any more
    expect(screen.getByRole('button', { name: 'Delete session' })).toBeDisabled();
  });

  it('keeps the last number when a poll fails', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    mockFetch([
      [
        /\/checkins\/count$/,
        () => jsonResponse({ error: { code: 'service_unavailable', message: 'x' } }, 503),
      ],
      [/\/sessions\/4$/, () => jsonResponse(open)],
    ]);
    renderAt('/sessions/4', ROUTE, <SessionPage />);
    const counter = within(await screen.findByRole('region', { name: 'Check-ins' }));
    await act(() => vi.advanceTimersByTimeAsync(CHECKIN_POLL_MS));
    expect(counter.getByText('7')).toBeInTheDocument();
  });

  it('closes the check-in and shows the group counts; the number present can change', async () => {
    let present = 6;
    const closed = () =>
      sessionDetail({
        status: 'closed',
        display_status: 'checkin_closed',
        checkin_count: 7,
        participants_present: present,
      });
    const summary = () =>
      checkinSummary({
        participants_present: present,
        base_count: Math.max(present, 7),
        checkins_exceed_present: present < 7,
      });
    const fetchMock = mockFetch([
      [/POST \/api\/v1\/sessions\/4\/close$/, () => jsonResponse(closed())],
      [
        /PATCH \/api\/v1\/sessions\/4$/,
        (init) => {
          present = JSON.parse(String(init?.body)).participants_present;
          return jsonResponse(closed());
        },
      ],
      [/\/sessions\/4\/checkins\/summary$/, () => jsonResponse(summary())],
      [/\/sessions\/4$/, () => jsonResponse(open)],
    ]);
    renderAt('/sessions/4?close=1', ROUTE, <SessionPage />);

    // ?close=1 (from the sessions home) opens the sheet at once; default = the check-ins
    const sheet = within(await screen.findByRole('dialog', { name: 'Close check-in' }));
    expect(sheet.getByText(/7 people checked in\./)).toBeInTheDocument();
    expect(sheet.getByLabelText('People at the class')).toHaveValue('7');
    await userEvent.click(sheet.getByRole('button', { name: 'One less' }));
    expect(sheet.getByText(/Fewer people than check-ins/)).toBeInTheDocument();
    await userEvent.click(sheet.getByRole('button', { name: 'Close check-in' }));
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST');
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({ participants_present: 6 });

    // group counts only, most frequent first, counted from the 7 check-ins (more than present)
    const card = within(await screen.findByRole('region', { name: 'Check-in summary' }));
    expect(card.getByText('present')).toBeInTheDocument();
    expect(card.getByText(/More check-ins than people present/)).toBeInTheDocument();
    expect(card.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'Knee3 of 7',
      'Low energy2 of 7',
      'Lower back1 of 7',
      'Poor sleep1 of 7',
    ]);
    expect(screen.queryByRole('button', { name: 'Close check-in' })).not.toBeInTheDocument();

    // the pencil changes the number present; the counts are loaded again
    await userEvent.click(
      card.getByRole('button', { name: 'Change the number of people present' }),
    );
    const dialog = within(screen.getByRole('dialog', { name: 'People at the class' }));
    await userEvent.click(dialog.getByRole('button', { name: 'One more' }));
    await userEvent.click(dialog.getByRole('button', { name: 'One more' }));
    await userEvent.click(dialog.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('3 of 8')).toBeInTheDocument();
    expect(screen.queryByText(/More check-ins than people present/)).not.toBeInTheDocument();
  });

  it('says when nobody checked in', async () => {
    const closed = sessionDetail({
      status: 'closed',
      display_status: 'checkin_closed',
      checkin_count: 0,
      participants_present: 5,
    });
    mockFetch([
      [
        /\/sessions\/4\/checkins\/summary$/,
        () =>
          jsonResponse(
            checkinSummary({
              checkin_count: 0,
              participants_present: 5,
              base_count: 5,
              low_energy_count: 0,
              poor_sleep_count: 0,
              discomfort: [],
            }),
          ),
      ],
      [/\/sessions\/4$/, () => jsonResponse(closed)],
    ]);
    renderAt('/sessions/4', ROUTE, <SessionPage />);
    expect(
      await screen.findByRole('heading', { name: 'No check-ins received' }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Stick to your plan/)).toBeInTheDocument();
    expect(screen.getByText(/5 present/)).toBeInTheDocument();
  });

  it('shows the reason when the check-in cannot be closed', async () => {
    mockFetch([
      [
        /POST \/api\/v1\/sessions\/4\/close$/,
        () =>
          jsonResponse(
            {
              error: {
                code: 'plan_not_ready',
                message: 'Plan 1 is not ready; finish the plan first',
              },
            },
            409,
          ),
      ],
      [/\/sessions\/4$/, () => jsonResponse(open)],
    ]);
    renderAt('/sessions/4', ROUTE, <SessionPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Close check-in' }));
    const sheet = within(screen.getByRole('dialog', { name: 'Close check-in' }));
    await userEvent.click(sheet.getByRole('button', { name: 'Close check-in' }));
    expect(await sheet.findByRole('alert')).toHaveTextContent('finish the plan first');
  });

  it('deletes a session without check-ins after a confirmation', async () => {
    const empty = sessionDetail({ checkin_count: 0 });
    const fetchMock = mockFetch([
      [/DELETE \/api\/v1\/sessions\/4$/, () => new Response(null, { status: 204 })],
      [/\/checkins\/count$/, () => jsonResponse({ count: 0, status: 'open' })],
      [/\/sessions\/4$/, () => jsonResponse(empty)],
    ]);
    renderAt('/sessions/4', ROUTE, <SessionPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Delete session' }));
    const dialog = within(screen.getByRole('dialog', { name: 'Delete this session?' }));
    await userEvent.click(dialog.getByRole('button', { name: 'Delete session' }));
    expect(await screen.findByText('other page')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/sessions/4',
      expect.objectContaining({ method: 'DELETE' }),
    );
  });

  it('edits a session with check-ins: the date is fixed', async () => {
    const fetchMock = mockFetch([
      [
        /PATCH \/api\/v1\/sessions\/4$/,
        () => jsonResponse({ ...open, group_name: 'Weekend flow' }),
      ],
      [/\/sessions\/groups/, () => jsonResponse([])],
      [/\/sessions\/4$/, () => jsonResponse(open)],
    ]);
    renderAt('/sessions/4', ROUTE, <SessionPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Edit session' }));
    const dialog = within(screen.getByRole('dialog', { name: 'Edit session' }));
    expect(dialog.getByLabelText('Date')).toBeDisabled();
    expect(dialog.getByLabelText('Start time')).toHaveValue('19:00');
    await userEvent.clear(dialog.getByLabelText('Group'));
    await userEvent.type(dialog.getByLabelText('Group'), 'Weekend flow');
    await userEvent.click(dialog.getByRole('button', { name: 'Save' }));

    expect(
      await screen.findByRole('heading', { name: 'Weekend flow', level: 1 }),
    ).toBeInTheDocument();
    const patch = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH');
    expect(JSON.parse(String(patch?.[1]?.body))).toEqual({ group_name: 'Weekend flow' });
  });

  it('says when the session does not exist', async () => {
    mockFetch([
      [/\/sessions\/77$/, () => jsonResponse({ error: { code: 'not_found', message: 'x' } }, 404)],
    ]);
    renderAt('/sessions/77', ROUTE, <SessionPage />);
    expect(await screen.findByText('Session not found')).toBeInTheDocument();
  });
});

describe('SessionQrPage', () => {
  it('shows the date and time, not the group, with the QR code and the live count', async () => {
    mockFetch([[/\/sessions\/4$/, () => jsonResponse(open)]]);
    renderAt('/sessions/4/qr', '/sessions/:id/qr', <SessionQrPage />);
    expect(await screen.findByRole('heading', { name: 'Scan to check in' })).toBeInTheDocument();
    expect(screen.getByText(/Tue, 22 Dec · 19:00/)).toBeInTheDocument();
    expect(screen.queryByText('Tuesday evening')).not.toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'QR code of the check-in link' })).toBeInTheDocument();
    expect(screen.getByText('7 people checked in')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Close full screen' })).toHaveAttribute(
      'href',
      '/sessions/4',
    );
  });

  it('shows that a closed check-in takes no more answers', async () => {
    mockFetch([[/\/sessions\/4$/, () => jsonResponse({ ...open, status: 'closed' })]]);
    renderAt('/sessions/4/qr', '/sessions/:id/qr', <SessionQrPage />);
    expect(await screen.findByText('The check-in is closed')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('img')).not.toBeInTheDocument());
  });
});
