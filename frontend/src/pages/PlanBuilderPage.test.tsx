// Integration: the plan builder page + usePlanBuilder + API client + global
// state, with fetch stubbed by a small in-memory API that answers every write
// with the whole plan and a new version (as the backend does).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { bodyAreas, exercises, families, pageOf, planDetail } from '../test/fixtures';
import { jsonResponse, mockFetch, renderAt } from '../test/utils';
import type { PlanDetail, PlanWarning } from '../types/api';
import { PlanBuilderPage } from './PlanBuilderPage';

const ROUTE = '/plans/:id';
const WARNINGS: PlanWarning[] = [
  {
    rule_id: 6,
    message:
      '"Half Split Hamstring Stretch – Static" needs a compensating exercise later in the class, but none follows.',
    item_ids: [702, 703],
  },
  {
    rule_id: 8,
    message: 'The plan lasts 4 min; the target is 45 min (allowed difference: 5 min).',
    item_ids: [],
  },
];

interface Api {
  fetchMock: ReturnType<typeof mockFetch>;
  writes: () => { method: string; url: string; body: unknown; ifMatch: string | null }[];
}

/** In-memory API for one plan: GET answers the current plan, writes bump the version. */
function builderApi(
  start: PlanDetail | null = planDetail(),
  options: {
    warnings?: PlanWarning[];
    failNextWrite?: number;
    finish?: (confirm: boolean) => PlanDetail;
  } = {},
): Api {
  let current = start;
  let version = 100;
  let failNext = options.failNextWrite;
  const answer = (change: (p: PlanDetail) => PlanDetail) => (init?: RequestInit) => {
    if (failNext) {
      const status = failNext;
      failNext = undefined;
      return jsonResponse({ error: { code: 'plan_changed', message: 'changed' } }, status);
    }
    void init;
    current = { ...change(current!), version: String(++version) };
    return jsonResponse(current);
  };
  const fetchMock = mockFetch([
    [
      /^GET .*\/plans\/\d+\/check$/,
      () =>
        jsonResponse({
          plan_id: current!.id,
          version: current!.version,
          warnings: options.warnings ?? WARNINGS,
        }),
    ],
    [
      /^GET .*\/plans\/\d+$/,
      () =>
        current
          ? jsonResponse(current)
          : jsonResponse({ error: { code: 'not_found', message: 'Plan 7 does not exist' } }, 404),
    ],
    [
      /^POST .*\/plans$/,
      (init) => {
        const body = JSON.parse(String(init?.body));
        current = planDetail({
          id: 9,
          title: body.title,
          items: [],
          duration_sec: 0,
          item_count: 0,
          target_duration_min: null,
          version: String(++version),
        });
        return jsonResponse(current, 201);
      },
    ],
    [
      /^POST .*\/plans\/\d+\/items$/,
      answer((p) => ({
        ...p,
        items: [...p.items, { ...planDetail().items[0], id: 800, phase: 'main', position: 9 }],
      })),
    ],
    [
      /^PATCH .*\/plans\/\d+\/items\/\d+$/,
      answer((p) => ({
        ...p,
        items: p.items.map((i) => (i.id === 701 ? { ...i, reps_count: 12, duration_sec: 24 } : i)),
      })),
    ],
    [
      /^DELETE .*\/plans\/\d+\/items\/\d+$/,
      answer((p) => ({ ...p, items: p.items.filter((i) => i.id !== 704) })),
    ],
    [/^PATCH .*\/plans\/\d+$/, answer((p) => ({ ...p, target_duration_min: 45 }))],
    [
      /^POST .*\/plans\/\d+\/finish$/,
      (init) => {
        const confirm = JSON.parse(String(init?.body)).confirm_warnings as boolean;
        current = { ...(options.finish?.(confirm) ?? current!), version: String(++version) };
        return jsonResponse({ plan: current, warnings: options.warnings ?? WARNINGS });
      },
    ],
    [
      /^POST .*\/plans\/\d+\/copies$/,
      () => jsonResponse(planDetail({ id: 12, title: 'Copy' }), 201),
    ],
    [/^GET .*\/families$/, () => jsonResponse(families)],
    [/^GET .*\/body-areas$/, () => jsonResponse(bodyAreas)],
    [/^GET .*\/exercises/, () => jsonResponse(pageOf(exercises))],
  ]);
  const writes = () =>
    fetchMock.mock.calls
      .filter(([, init]) => init?.method && init.method !== 'GET')
      .map(([url, init]) => ({
        method: init!.method!,
        url: String(url),
        body: init!.body ? JSON.parse(String(init!.body)) : undefined,
        ifMatch: (init!.headers as Record<string, string>)['If-Match'] ?? null,
      }));
  return { fetchMock, writes };
}

function checkCalls(api: Api) {
  return api.fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/check')).length;
}

afterEach(() => vi.unstubAllGlobals());

describe('PlanBuilderPage', () => {
  it('shows the plan by phase with reps, sides, times and the live check', async () => {
    builderApi();
    renderAt('/plans/7', ROUTE, <PlanBuilderPage />);

    expect(
      await screen.findByRole('heading', { name: 'Hips and hamstrings (copy)', level: 1 }),
    ).toBeInTheDocument();
    const warmUp = screen.getByRole('region', { name: 'Warm-up' });
    expect(within(warmUp).getByLabelText('Reps of Ankle Circles – Seated')).toHaveValue('10');
    expect(within(warmUp).getByText('Symmetric')).toBeInTheDocument();
    expect(within(warmUp).getByText('0:20')).toBeInTheDocument();
    const main = screen.getByRole('region', { name: 'Main part' });
    expect(
      within(main)
        .getAllByLabelText('Side of Half Split Hamstring Stretch – Static')
        .map((s) => (s as HTMLSelectElement).value),
    ).toEqual(['left', 'right']);
    expect(screen.getAllByText('4 min').length).toBeGreaterThan(0);
    expect(screen.getByText('Within ±5 min')).toBeInTheDocument();

    // narrow screen: the warnings pill opens the plan check
    await userEvent.click(await screen.findByRole('button', { name: /2 warnings/ }));
    const sheet = screen.getByRole('dialog', { name: 'Plan check' });
    expect(
      within(sheet).getByRole('heading', { name: /Compensation missing/ }),
    ).toBeInTheDocument();
    expect(within(sheet).getByText(WARNINGS[1].message)).toBeInTheDocument();
    expect(within(sheet).getByText('Passed · 6 rules')).toBeInTheDocument();
    expect(within(sheet).queryByText(/BR\d/)).not.toBeInTheDocument();

    expect(within(sheet).getByText(/, exercises? \d/)).toBeInTheDocument();
    await userEvent.click(within(sheet).getByRole('button', { name: 'Show in plan' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(document.getElementById('plan-item-702')).toHaveClass('plan-item--highlighted');
    expect(document.getElementById('plan-item-701')).not.toHaveClass('plan-item--highlighted');
  });

  it('saves a reps change with the version it is based on, then checks again', async () => {
    const api = builderApi();
    renderAt('/plans/7', ROUTE, <PlanBuilderPage />);
    const reps = await screen.findByLabelText('Reps of Ankle Circles – Seated');
    await waitFor(() => expect(checkCalls(api)).toBe(1));

    await userEvent.clear(reps);
    await userEvent.type(reps, '12{Enter}');
    await waitFor(() => expect(checkCalls(api)).toBe(2));
    expect(api.writes()).toEqual([
      {
        method: 'PATCH',
        url: '/api/v1/plans/7/items/701',
        body: { reps_count: 12 },
        ifMatch: '"100"',
      },
    ]);
    expect(screen.getByText('0:24')).toBeInTheDocument();
    expect(screen.getByText('All changes saved')).toBeInTheDocument();
  });

  it('refuses invalid reps without a request', async () => {
    const api = builderApi();
    renderAt('/plans/7', ROUTE, <PlanBuilderPage />);
    const reps = await screen.findByLabelText('Reps of Ankle Circles – Seated');
    await userEvent.clear(reps);
    await userEvent.type(reps, '0');
    await userEvent.tab();
    expect(screen.getByText('Use 1–200.')).toBeInTheDocument();
    expect(reps).toHaveAttribute('aria-invalid', 'true');
    expect(api.writes()).toEqual([]);
  });

  it('changes a side, removes an item and sets the target, one request each', async () => {
    const api = builderApi();
    renderAt('/plans/7', ROUTE, <PlanBuilderPage />);
    const [left] = await screen.findAllByLabelText('Side of Half Split Hamstring Stretch – Static');
    await userEvent.selectOptions(left, 'Alternating');
    await userEvent.click(screen.getByRole('button', { name: "Remove Child's Pose – Static" }));
    await userEvent.selectOptions(screen.getByLabelText('Target'), '45 min');
    await waitFor(() => expect(api.writes()).toHaveLength(3));
    const [side, removed, target] = api.writes();
    expect(side).toMatchObject({
      method: 'PATCH',
      url: '/api/v1/plans/7/items/702',
      body: { side: 'both' },
      ifMatch: '"100"',
    });
    // each write is based on the version the previous one returned
    expect(removed).toMatchObject({
      method: 'DELETE',
      url: '/api/v1/plans/7/items/704',
      ifMatch: '"101"',
    });
    expect(target).toMatchObject({
      method: 'PATCH',
      url: '/api/v1/plans/7',
      body: { target_duration_min: 45 },
      ifMatch: '"102"',
    });
    expect(screen.queryByText("Child's Pose – Static")).not.toBeInTheDocument();
  });

  it('adds an exercise from the library with 10 reps to the chosen phase', async () => {
    const api = builderApi();
    renderAt('/plans/7', ROUTE, <PlanBuilderPage />);
    await userEvent.click(
      await screen.findByRole('button', { name: 'Add exercise to the main part' }),
    );
    const picker = screen.getByRole('dialog', { name: 'Add exercise' });
    expect(within(picker).getByRole('button', { name: 'Main part' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    // how many exercises are shown and how many match
    expect(await within(picker).findByText(/^\d+ of \d+ exercises?$/)).toBeInTheDocument();
    await userEvent.click(within(picker).getByRole('button', { name: 'Cool-down' }));
    await userEvent.click(
      await within(picker).findByRole('button', {
        name: 'Add Ankle Circles – Standing to the cool-down',
      }),
    );
    await waitFor(() => expect(api.writes()).toHaveLength(1));
    expect(api.writes()[0]).toMatchObject({
      method: 'POST',
      url: '/api/v1/plans/7/items',
      body: { exercise_id: 1, phase: 'cool_down', reps_count: 10 },
    });
    expect(api.fetchMock).toHaveBeenCalledWith(
      '/api/v1/exercises?sort=name&limit=20&offset=0',
      expect.anything(),
    );
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('shows the library and the check as side panels on wide screens', async () => {
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: true,
      media: query,
      addEventListener: () => {},
      removeEventListener: () => {},
    }));
    const api = builderApi();
    renderAt('/plans/7', ROUTE, <PlanBuilderPage />);
    const library = await screen.findByRole('complementary', { name: 'Library' });
    expect(await screen.findByRole('heading', { name: /Plan check/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Add exercise to the warm-up' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(within(library).getByRole('button', { name: 'Warm-up' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    // the five filters of the library
    await userEvent.selectOptions(within(library).getByLabelText('Starting pose'), 'seated');
    await userEvent.selectOptions(await within(library).findByLabelText('Body part'), 'Knee');
    await waitFor(() => {
      const urls = api.fetchMock.mock.calls.map(([u]) => String(u));
      const url = urls.filter((u) => u.includes('/exercises?')).pop();
      expect(url).toContain('starting_pose=seated');
      expect(url).toContain('body_area_id=9');
    });
    const add = await within(library).findByRole('button', {
      name: 'Add Ankle Circles – Seated to the warm-up',
    });
    // already in the plan: marked, and adding it again says so
    const row = add.closest('li') as HTMLElement;
    expect(within(row).getByText(/In plan · Warm-up$/)).toBeInTheDocument();
    expect(within(library).getAllByText(/In plan/)).toHaveLength(1);
    await userEvent.click(add);
    await waitFor(() =>
      expect(api.writes()[0]?.body).toEqual({ exercise_id: 2, phase: 'warm_up', reps_count: 10 }),
    );
    expect(
      screen.getByText('Ankle Circles – Seated is already in this plan. It was added again.'),
    ).toBeInTheDocument();
  });

  it('finishes with warnings only after "Finish anyway"', async () => {
    const api = builderApi(planDetail(), {
      finish: (confirm) =>
        planDetail({
          status: confirm ? 'reviewed' : 'completed',
          display_status: confirm ? 'ready' : 'draft',
        }),
    });
    renderAt('/plans/7', ROUTE, <PlanBuilderPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Finish plan' }));
    const confirm = await screen.findByRole('dialog', { name: 'Finish with 2 warnings?' });
    expect(within(confirm).getByText('Compensation missing')).toBeInTheDocument();
    expect(within(confirm).getByText('Duration far from the target')).toBeInTheDocument();
    await userEvent.click(within(confirm).getByRole('button', { name: 'Finish anyway' }));
    expect(await screen.findByText('other page')).toBeInTheDocument(); // back to the list
    expect(screen.getByRole('status')).toHaveTextContent('“Hips and hamstrings (copy)” is ready');
    expect(api.writes().map((w) => w.body)).toEqual([
      { confirm_warnings: false },
      { confirm_warnings: true },
    ]);
  });

  it('asks for a target before finishing', async () => {
    const api = builderApi(planDetail({ target_duration_min: null }));
    renderAt('/plans/7', ROUTE, <PlanBuilderPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Finish plan' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Set the target duration first.');
    expect(screen.getByLabelText('Target')).toHaveFocus();
    expect(api.writes()).toEqual([]);
  });

  it('reloads the plan when it was changed meanwhile (412)', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const api = builderApi(planDetail(), { failNextWrite: 412 });
    renderAt('/plans/7', ROUTE, <PlanBuilderPage />);
    await userEvent.click(
      await screen.findByRole('button', { name: "Remove Child's Pose – Static" }),
    );
    expect(
      await screen.findByText('The plan was changed meanwhile. The latest version is shown.'),
    ).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("Child's Pose – Static")).toBeInTheDocument());
    const planGets = api.fetchMock.mock.calls.filter(
      ([url, init]) => /plans\/7$/.test(String(url)) && !init?.method,
    );
    expect(planGets.length).toBeGreaterThanOrEqual(2);
  });

  it('creates a new plan with the first action, not before', async () => {
    const api = builderApi(null);
    renderAt('/plans/new', ROUTE, <PlanBuilderPage />);
    const name = screen.getByLabelText('Plan name');
    expect(name).toHaveFocus();
    expect(name).toHaveAttribute('placeholder', 'Untitled plan');
    expect(api.fetchMock).not.toHaveBeenCalled();

    await userEvent.type(name, 'Evening stretch{Enter}');
    expect(
      await screen.findByRole('heading', { name: 'Evening stretch', level: 1 }),
    ).toBeInTheDocument();
    expect(api.writes()).toEqual([
      { method: 'POST', url: '/api/v1/plans', body: { title: 'Evening stretch' }, ifMatch: null },
    ]);
  });

  it('calls a plan without a name "Untitled plan" when an exercise comes first', async () => {
    const api = builderApi(null);
    renderAt('/plans/new', ROUTE, <PlanBuilderPage />);
    await userEvent.click(screen.getByRole('button', { name: 'Add exercise to the warm-up' }));
    await userEvent.click(
      await screen.findByRole('button', { name: 'Add Ankle Circles – Seated to the warm-up' }),
    );
    await waitFor(() => expect(api.writes()).toHaveLength(2));
    expect(api.writes()[0].body).toEqual({ title: 'Untitled plan' });
    expect(api.writes()[1]).toMatchObject({
      url: '/api/v1/plans/9/items',
      body: { exercise_id: 2, phase: 'warm_up', reps_count: 10 },
    });
  });

  it('shows a locked plan read only, by phase, with "Duplicate to edit"', async () => {
    const locked = planDetail({
      is_locked: true,
      display_status: 'locked',
      status: 'reviewed',
      used_count: 2,
      last_used_at: '2026-12-15T16:00:00Z',
    });
    locked.items[3] = {
      ...locked.items[3],
      exercise: { ...locked.items[3].exercise, is_active: false },
    };
    const api = builderApi(locked);
    renderAt('/plans/7', ROUTE, <PlanBuilderPage />);

    expect(
      await screen.findByRole('heading', { name: 'Hips and hamstrings (copy)', level: 1 }),
    ).toBeInTheDocument();
    expect(screen.getByText('Locked')).toBeInTheDocument();
    expect(
      screen.getByText(/^4 min · 4 exercises · used in 2 classes, last on \w{3}, 15 Dec/),
    ).toBeInTheDocument();
    expect(screen.getByText(/used in 2 classes, so it can’t be changed/)).toBeInTheDocument();
    expect(screen.getByText(/You can still schedule it/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Schedule a session' })).toHaveAttribute(
      'href',
      `/sessions?new=1&plan=${locked.id}`,
    );
    const main = screen.getByRole('region', { name: 'Main part' });
    expect(within(main).getByText('2:00')).toBeInTheDocument(); // phase time
    expect(
      within(main)
        .getAllByText(/^4 reps × 15 s · (Left|Right)$/)
        .map((e) => e.textContent),
    ).toEqual(['4 reps × 15 s · Left', '4 reps × 15 s · Right']);
    const coolDown = screen.getByRole('region', { name: 'Cool-down' });
    expect(within(coolDown).getByText('8 reps × 15 s · Symmetric')).toBeInTheDocument();
    expect(within(coolDown).getByText('Not in the library any more')).toBeInTheDocument();
    // nothing to edit
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Remove|^Move/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Finish plan' })).not.toBeInTheDocument();
    expect(checkCalls(api)).toBe(0);

    await userEvent.click(screen.getByRole('button', { name: 'Duplicate to edit' }));
    await waitFor(() =>
      expect(api.writes()[0]).toMatchObject({ method: 'POST', url: '/api/v1/plans/7/copies' }),
    );
    expect(await screen.findByText('Copy created: Copy')).toBeInTheDocument();
  });

  it('shows "Plan not found" for an unknown or invalid plan', async () => {
    builderApi(null);
    const { unmount } = renderAt('/plans/7', ROUTE, <PlanBuilderPage />);
    expect(await screen.findByText('Plan not found')).toBeInTheDocument();
    unmount();
    const api = builderApi(null);
    renderAt('/plans/abc', ROUTE, <PlanBuilderPage />);
    expect(screen.getByText('Plan not found')).toBeInTheDocument();
    expect(api.fetchMock).not.toHaveBeenCalled();
  });
});
