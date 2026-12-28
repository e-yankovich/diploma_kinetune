// Integration: the group history page (US6.2) + API client, with fetch stubbed.
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { pageOf } from '../test/fixtures';
import { jsonResponse, mockFetch, renderAt } from '../test/utils';
import type { GroupSession, GroupSummary } from '../types/api';
import { GroupHistoryPage } from './GroupHistoryPage';

const summary: GroupSummary = {
  group_name: 'Tuesday evening',
  class_count: 6,
  average_present: 7.5,
  checkin_share: 0.857,
  recent_class_count: 5,
  factors: [
    { factor: 'discomfort', body_area_id: 9, name: 'Knee', class_count: 4 },
    { factor: 'low_energy', body_area_id: null, name: null, class_count: 1 },
  ],
};

function groupSession(overrides: Partial<GroupSession> = {}): GroupSession {
  return {
    id: 1,
    starts_at: '2025-12-02T17:00:00Z',
    plan: { id: 1, title: 'Hips and hamstrings' },
    participants_present: 8,
    checkin_count: 6,
    base_count: 8,
    low_energy_count: 0,
    poor_sleep_count: 1,
    discomfort: [{ body_area_id: 9, code: 'knee', name: 'Knee', count: 4 }],
    accepted_changes: [
      { kind: 'replacement', exercise_name: 'Half-Kneeling', new_exercise_name: 'Standing' },
      { kind: 'alternative', exercise_name: 'Pigeon', new_exercise_name: 'Figure-Four' },
      { kind: 'advice', exercise_name: 'Frog', new_exercise_name: null },
    ],
    ...overrides,
  };
}

const PATH = '/groups?name=Tuesday%20evening';
const render = (path = PATH) => renderAt(path, '/groups', <GroupHistoryPage />);

describe('GroupHistoryPage', () => {
  it('shows totals, repeated factors and the classes with accepted changes', async () => {
    mockFetch([
      [/groups\/summary\?group_name=Tuesday(\+|%20)evening$/, () => jsonResponse(summary)],
      [/groups\/sessions\?/, () => jsonResponse(pageOf([groupSession()]))],
    ]);
    render();

    expect(await screen.findByRole('heading', { name: 'Tuesday evening' })).toBeInTheDocument();
    const totals = within(screen.getByRole('region', { name: 'Totals' }));
    expect(totals.getByText('6')).toBeInTheDocument();
    expect(totals.getByText('7.5')).toBeInTheDocument();
    expect(totals.getByText('86%')).toBeInTheDocument();

    const repeats = within(screen.getByRole('region', { name: 'What repeats' }));
    expect(repeats.getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'Knee4 of 5 classes',
      'Low energy1 of 5 classes',
    ]);

    expect(await screen.findByRole('link', { name: /Tue, 2 Dec 2025 · 19:00/ })).toHaveAttribute(
      'href',
      '/sessions/1',
    );
    expect(screen.getByText('8 present · 6 checked in')).toBeInTheDocument();
    expect(screen.getByText(/Knee 4 of 8 · Poor sleep 1 of 8/)).toBeInTheDocument();
    expect(screen.getByText('Half-Kneeling → Standing')).toBeInTheDocument();
    expect(screen.getByText('Pigeon, or Figure-Four')).toBeInTheDocument();
    expect(screen.getByText(/^Frog: fewer reps/)).toBeInTheDocument();
  });

  it('loads more classes', async () => {
    mockFetch([
      [/groups\/summary/, () => jsonResponse(summary)],
      [
        /groups\/sessions\?.*offset=1/,
        () =>
          jsonResponse(pageOf([groupSession({ id: 2, plan: { id: 2, title: 'Back care' } })], 2)),
      ],
      [/groups\/sessions\?/, () => jsonResponse(pageOf([groupSession()], 2))],
    ]);
    render();
    await userEvent.click(await screen.findByRole('button', { name: 'Show more · 1 left' }));
    expect(await screen.findByText('Back care')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Show more/ })).not.toBeInTheDocument();
  });

  it('waits for two completed classes (AC1)', async () => {
    mockFetch([
      [/groups\/summary/, () => jsonResponse({ ...summary, class_count: 1 })],
      [/groups\/sessions/, () => jsonResponse(pageOf([groupSession()]))],
    ]);
    render();
    expect(await screen.findByText('Not enough classes yet')).toBeInTheDocument();
    expect(screen.queryByText('What repeats')).not.toBeInTheDocument();
  });

  it('classes without check-ins say nothing about factors', async () => {
    mockFetch([
      [/groups\/summary/, () => jsonResponse({ ...summary, recent_class_count: 0, factors: [] })],
      [/groups\/sessions/, () => jsonResponse(pageOf([]))],
    ]);
    render();
    expect(await screen.findByText('No check-ins in these classes yet.')).toBeInTheDocument();
  });

  it('shows an error with retry, and a message without a name', async () => {
    let fail = true;
    mockFetch([
      [
        /groups\/summary/,
        () =>
          fail
            ? jsonResponse({ error: { code: 'service_unavailable', message: 'Down' } }, 503)
            : jsonResponse(summary),
      ],
      [/groups\/sessions/, () => jsonResponse(pageOf([]))],
    ]);
    const { unmount } = render();
    expect(await screen.findByText('The group history could not be loaded')).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole('button', { name: /try again|retry/i }));
    expect(await screen.findByRole('heading', { name: 'Tuesday evening' })).toBeInTheDocument();
    unmount();

    render('/groups');
    expect(screen.getByText('No group chosen')).toBeInTheDocument();
  });
});
