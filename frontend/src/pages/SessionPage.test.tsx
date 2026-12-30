// Integration: session page + live counter + dialogs + API client, with fetch stubbed.
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CHECKIN_POLL_MS } from '../hooks/useSessions';
import { AGENT_POLL_MS } from '../hooks/useAgent';
import {
  agentRun,
  agentState,
  aiRecommendations,
  checkinSummary,
  planDetail,
  sessionDetail,
  sessionRecommendations,
} from '../test/fixtures';
import { jsonResponse, mockFetch, renderAt } from '../test/utils';
import { SessionPage } from './SessionPage';
import { SessionQrPage } from './SessionQrPage';

const open = sessionDetail({ display_status: 'checkin_open', checkin_count: 7 });
const ROUTE = '/sessions/:id';
// after closing the page loads the class plan and the recommendations
const noAi: [RegExp, () => Response] = [
  /GET .*\/sessions\/4\/agent$/,
  () => jsonResponse(agentState({ is_available: false })),
];
const noRecommendations: [RegExp, () => Response][] = [
  noAi,
  [/GET \/api\/v1\/plans\/1$/, () => jsonResponse(planDetail({ id: 1 }))],
  [/\/sessions\/4\/recommendations$/, () => jsonResponse(sessionRecommendations({ items: [] }))],
];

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
    // the plan can be taught from at any time
    expect(screen.getByRole('link', { name: 'Open class view' })).toHaveAttribute(
      'href',
      '/sessions/4/class',
    );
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
      ...noRecommendations,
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
      ...noRecommendations,
      [/\/sessions\/4$/, () => jsonResponse(closed)],
    ]);
    renderAt('/sessions/4', ROUTE, <SessionPage />);
    expect(
      await screen.findByRole('heading', { name: 'No check-ins received' }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Stick to your plan/)).toBeInTheDocument();
    expect(screen.getByText(/5 present/)).toBeInTheDocument();
    // no recommendations: the class can start at once
    expect(await screen.findByRole('button', { name: 'Start class' })).toBeEnabled();
  });

  describe('Prepare for class', () => {
    const closed = (overrides = {}) =>
      sessionDetail({
        status: 'closed',
        display_status: 'checkin_closed',
        checkin_count: 7,
        participants_present: 8,
        ...overrides,
      });
    const summary = () =>
      checkinSummary({ participants_present: 8, base_count: 8, checkins_exceed_present: false });

    it('shows the cards in the plan, decides, undoes and finishes the preparation', async () => {
      let recs = sessionRecommendations();
      const setDecision = (id: number, decision: 'accepted' | 'declined' | null) => {
        recs = {
          ...recs,
          items: recs.items.map((c) => (c.id === id ? { ...c, decision } : c)),
        };
        return jsonResponse(recs);
      };
      const fetchMock = mockFetch([
        [
          /POST \/api\/v1\/sessions\/4\/recommendations\/(\d+)\/decision$/,
          (init) => {
            const url = fetchMock.mock.lastCall?.[0];
            const id = Number(/recommendations\/(\d+)/.exec(String(url))?.[1]);
            return setDecision(id, JSON.parse(String(init?.body)).decision);
          },
        ],
        [
          /DELETE \/api\/v1\/sessions\/4\/recommendations\/31\/decision$/,
          () => setDecision(31, null),
        ],
        [
          /POST \/api\/v1\/sessions\/4\/finish-preparation$/,
          () =>
            jsonResponse({
              session: closed({ status: 'reviewed', display_status: 'ready' }),
              warnings: [],
            }),
        ],
        [/\/sessions\/4\/checkins\/summary$/, () => jsonResponse(summary())],
        [/GET \/api\/v1\/plans\/1$/, () => jsonResponse(planDetail({ id: 1 }))],
        noAi,
        [/\/sessions\/4\/recommendations$/, () => jsonResponse(recs)],
        [/\/sessions\/4$/, () => jsonResponse(closed())],
      ]);
      renderAt('/sessions/4', ROUTE, <SessionPage />);

      expect(
        await screen.findByRole('heading', { name: 'Prepare for class', level: 1 }),
      ).toBeInTheDocument();
      expect(await screen.findByText('0 of 2 decided')).toBeInTheDocument();

      // one card for the left/right pair; the right item is not listed again
      expect(screen.getByText('Replacement for everyone')).toBeInTheDocument();
      expect(
        screen.getByText(
          (_, el) =>
            el?.className === 'rec-card__trigger' &&
            el.textContent === 'Knee · 4 of 8, Low energy · 2 of 8',
        ),
      ).toBeInTheDocument();
      expect(
        screen.getByText('A gentler version of the same stretch, a lower load on the knee.'),
      ).toBeInTheDocument();
      expect(screen.getByText('In your plan')).toBeInTheDocument();
      expect(screen.getByText('4 reps each side')).toBeInTheDocument();
      expect(screen.getByText('Replace with')).toBeInTheDocument();
      expect(screen.getByText('5 reps each side')).toBeInTheDocument();
      expect(screen.getByText(/^No suitable substitute was found/)).toBeInTheDocument();
      expect(screen.getAllByText(/Half Split Hamstring Stretch/)).toHaveLength(1);
      expect(screen.getByText('Ankle Circles – Seated')).toBeInTheDocument();
      // a warning: general advice, "Skip" / "Remind in class"
      expect(screen.getByText('Keep in mind')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Remind in class' })).toBeInTheDocument();

      const finish = screen.getByRole('button', { name: 'Finish preparation' });
      expect(finish).toBeDisabled();
      expect(screen.getByText('Decide on all 2 recommendations to continue')).toBeInTheDocument();

      // only the cards
      await userEvent.click(screen.getByRole('button', { name: 'Only changes' }));
      expect(screen.queryByText('Ankle Circles – Seated')).not.toBeInTheDocument();
      await userEvent.click(screen.getByRole('button', { name: 'Full plan' }));

      // accept: the card collapses to the new exercise with Undo
      await userEvent.click(screen.getByRole('button', { name: 'Accept' }));
      expect(await screen.findByText('Accepted')).toBeInTheDocument();
      expect(screen.getByText('Replacement')).toBeInTheDocument(); // the short tag
      expect(screen.getByText('Supine Hamstring Stretch – Static')).toBeInTheDocument();
      expect(screen.getByText('5 reps each side')).toBeInTheDocument(); // reps and side stay
      expect(screen.getByText('1 of 2 decided')).toBeInTheDocument();
      const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST');
      expect(post?.[0]).toBe('/api/v1/sessions/4/recommendations/31/decision');
      expect(JSON.parse(String(post?.[1]?.body))).toEqual({ decision: 'accepted' });

      // undo: the card is open again
      await userEvent.click(
        screen.getByRole('button', {
          name: 'Undo the decision on Half Split Hamstring Stretch – Static',
        }),
      );
      expect(await screen.findByRole('button', { name: 'Accept' })).toBeInTheDocument();

      await userEvent.click(screen.getByRole('button', { name: 'Decline' }));
      await userEvent.click(await screen.findByRole('button', { name: 'Remind in class' }));
      expect(await screen.findByText('2 of 2 decided')).toBeInTheDocument();
      // declined: no coloured tag any more, the text says what was declined
      expect(screen.getByText('Replacement declined')).toBeInTheDocument();
      expect(screen.queryByText('Replacement')).not.toBeInTheDocument();
      expect(screen.getByText('Reminder on')).toBeInTheDocument();

      await userEvent.click(screen.getByRole('button', { name: 'Finish preparation' }));
      expect(await screen.findByText('Preparation finished')).toBeInTheDocument();
      const done = fetchMock.mock.calls.find(([url]) => String(url).endsWith('finish-preparation'));
      expect(JSON.parse(String(done?.[1]?.body))).toEqual({
        recommendation_set: 'rules',
        confirm_warnings: false,
      });
      // the class starts: the class view opens
      expect(screen.getByText('other page')).toBeInTheDocument();
    });

    it('asks before a new number present resets the decisions', async () => {
      const recs = sessionRecommendations({
        items: sessionRecommendations().items.map((c) => ({ ...c, decision: 'accepted' })),
      });
      const fetchMock = mockFetch([
        [/PATCH \/api\/v1\/sessions\/4$/, () => jsonResponse(closed({ participants_present: 9 }))],
        [/\/sessions\/4\/checkins\/summary$/, () => jsonResponse(summary())],
        [/GET \/api\/v1\/plans\/1$/, () => jsonResponse(planDetail({ id: 1 }))],
        noAi,
        [/\/sessions\/4\/recommendations$/, () => jsonResponse(recs)],
        [/\/sessions\/4$/, () => jsonResponse(closed())],
      ]);
      renderAt('/sessions/4', ROUTE, <SessionPage />);
      await screen.findByText('2 of 2 decided');

      await userEvent.click(
        screen.getByRole('button', { name: 'Change the number of people present' }),
      );
      const dialog = within(screen.getByRole('dialog', { name: 'People at the class' }));
      await userEvent.click(dialog.getByRole('button', { name: 'One more' }));
      await userEvent.click(dialog.getByRole('button', { name: 'Save' }));

      const confirm = within(
        screen.getByRole('dialog', { name: 'Recalculate the recommendations?' }),
      );
      expect(confirm.getByText(/Your 2 decisions will be reset/)).toBeInTheDocument();
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(false);
      await userEvent.click(confirm.getByRole('button', { name: 'Change to 9' }));

      expect(await screen.findByText('Recommendations recalculated')).toBeInTheDocument();
      const patch = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH');
      expect(JSON.parse(String(patch?.[1]?.body))).toEqual({
        participants_present: 9,
        confirm_recalculation: true,
      });
    });

    it('shows new warnings of the session plan and finishes anyway', async () => {
      const recs = sessionRecommendations({
        most_of_main_part_affected: true,
        items: sessionRecommendations().items.map((c) => ({ ...c, decision: 'accepted' })),
      });
      const bodies: unknown[] = [];
      mockFetch([
        [
          /POST \/api\/v1\/sessions\/4\/finish-preparation$/,
          (init) => {
            const body = JSON.parse(String(init?.body));
            bodies.push(body);
            return body.confirm_warnings
              ? jsonResponse({
                  session: closed({ status: 'reviewed', display_status: 'ready' }),
                  warnings: [],
                })
              : jsonResponse({
                  session: closed(),
                  warnings: [
                    {
                      rule_id: 4,
                      message: 'Warm up the hips before this stretch.',
                      item_ids: [702],
                    },
                  ],
                });
          },
        ],
        [/\/sessions\/4\/checkins\/summary$/, () => jsonResponse(summary())],
        [/GET \/api\/v1\/plans\/1$/, () => jsonResponse(planDetail({ id: 1 }))],
        noAi,
        [/\/sessions\/4\/recommendations$/, () => jsonResponse(recs)],
        [/\/sessions\/4$/, () => jsonResponse(closed())],
      ]);
      renderAt('/sessions/4', ROUTE, <SessionPage />);
      expect(
        await screen.findByText(/Many exercises of the main part are affected/),
      ).toBeInTheDocument();

      await userEvent.click(await screen.findByRole('button', { name: 'Finish preparation' }));
      const sheet = within(
        await screen.findByRole('dialog', { name: 'Finish with 1 new warning?' }),
      );
      expect(sheet.getByText('Warm up the hips before this stretch.')).toBeInTheDocument();
      await userEvent.click(sheet.getByRole('button', { name: 'Finish anyway' }));
      expect(await screen.findByText('Preparation finished')).toBeInTheDocument();
      expect(bodies).toEqual([
        { recommendation_set: 'rules', confirm_warnings: false },
        { recommendation_set: 'rules', confirm_warnings: true },
      ]);
    });

    describe('Rules and AI', () => {
      /** Session 4 with 2 cards; `server` changes what the next requests answer. */
      function setup(server: {
        agent: ReturnType<typeof agentState>;
        rules?: ReturnType<typeof sessionRecommendations>;
        ai?: ReturnType<typeof aiRecommendations>;
        session?: ReturnType<typeof closed>;
        ask?: (body: { wish: string | null; confirm_replace: boolean }) => Response;
      }) {
        const decideAll = (decision: 'accepted') => {
          server.ai = aiRecommendations({
            items: aiRecommendations().items.map((c) => ({ ...c, decision })),
          });
        };
        const fetchMock = mockFetch([
          [/GET .*\/sessions\/4\/agent$/, () => jsonResponse(server.agent)],
          [
            /POST .*\/sessions\/4\/agent$/,
            (init) =>
              server.ask?.(JSON.parse(String(init?.body))) ?? jsonResponse(server.agent, 202),
          ],
          [
            /POST .*\/recommendations\/13\d\/decision$/,
            () => {
              decideAll('accepted');
              return jsonResponse(server.ai);
            },
          ],
          [
            /POST .*\/sessions\/4\/finish-preparation$/,
            () =>
              jsonResponse({
                session: closed({
                  status: 'reviewed',
                  display_status: 'ready',
                  recommendation_set: 'ai',
                }),
                warnings: [],
              }),
          ],
          [/\/sessions\/4\/checkins\/summary$/, () => jsonResponse(summary())],
          [/GET \/api\/v1\/plans\/1$/, () => jsonResponse(planDetail({ id: 1 }))],
          [
            /\/sessions\/4\/recommendations\?set=ai$/,
            () => jsonResponse(server.ai ?? aiRecommendations()),
          ],
          [
            /\/sessions\/4\/recommendations$/,
            () => jsonResponse(server.rules ?? sessionRecommendations()),
          ],
          [/\/sessions\/4$/, () => jsonResponse(server.session ?? closed())],
        ]);
        renderAt('/sessions/4', ROUTE, <SessionPage />);
        return fetchMock;
      }

      const ready = () => agentState({ has_set: true, run: agentRun({ status: 'done' }) });

      it('shows no AI card when AI is not available', async () => {
        setup({ agent: agentState({ is_available: false }) });
        await screen.findByText('0 of 2 decided');
        expect(screen.queryByRole('button', { name: 'Ask AI' })).not.toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Finish preparation' })).toBeInTheDocument();
      });

      it('asks with a wish, shows the steps, opens the AI set and finishes with it', async () => {
        vi.useFakeTimers({ shouldAdvanceTime: true });
        const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
        const bodies: unknown[] = [];
        const server: Parameters<typeof setup>[0] = {
          agent: agentState(),
          ask: (body) => {
            bodies.push(body);
            server.agent = agentState({ run: agentRun({ wish: body.wish }) });
            return jsonResponse(server.agent, 202);
          },
        };
        const fetchMock = setup(server);
        await user.type(
          await screen.findByLabelText(/Anything AI should consider/),
          'I want everyone to stay on the mat',
        );
        expect(screen.getByText(/Don’t write names or health details/)).toBeInTheDocument();
        await user.click(screen.getByRole('button', { name: 'Ask AI' }));

        expect(
          await screen.findByRole('heading', { name: 'AI is preparing its set' }),
        ).toBeInTheDocument();
        expect(bodies).toEqual([
          { wish: 'I want everyone to stay on the mat', confirm_replace: false },
        ]);
        expect(screen.getByText('Reading what the group reported')).toBeInTheDocument();
        // the Rules set stays usable
        expect(screen.getByRole('button', { name: 'Accept' })).toBeEnabled();

        const step = (tool: string) => ({ tool, is_error: false });
        server.agent = agentState({
          run: agentRun({ steps: [step('get_group_report'), step('get_allowed_exercises')] }),
        });
        await act(() => vi.advanceTimersByTimeAsync(AGENT_POLL_MS));
        expect(await screen.findByText('Found the allowed exercises')).toBeInTheDocument();
        expect(screen.getByText('Checking the set against the plan rules')).toBeInTheDocument();

        server.agent = ready();
        await act(() => vi.advanceTimersByTimeAsync(AGENT_POLL_MS));
        expect(await screen.findByText('The AI set is ready')).toBeInTheDocument();
        expect(await screen.findByRole('button', { name: 'AI' })).toHaveAttribute(
          'aria-pressed',
          'true',
        );
        expect(
          screen.getByText(
            'AI chooses only from exercises the rules allow. 1 of 2 suggestions differs from Rules.',
          ),
        ).toBeInTheDocument();
        expect(screen.getByText(/You asked: “I want everyone/)).toBeInTheDocument();
        expect(
          screen.getByText('Every suggested exercise is done sitting or lying.'),
        ).toBeInTheDocument();
        // only the card with another exercise has the mark
        expect(screen.getAllByText('Different from Rules')).toHaveLength(1);
        expect(screen.queryByText('Same as Rules')).not.toBeInTheDocument();
        expect(
          screen.getByText('Rules suggest: Supine Hamstring Stretch – Static'),
        ).toBeInTheDocument();
        expect(screen.getByRole('heading', { name: 'Notes from AI' })).toBeInTheDocument();

        // the Rules set is untouched
        await user.click(screen.getByRole('button', { name: 'Rules' }));
        expect(screen.getByText('Supine Hamstring Stretch – Static')).toBeInTheDocument();
        expect(screen.queryByText('Notes from AI')).not.toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Finish with Rules set' })).toBeDisabled();

        await user.click(screen.getByRole('button', { name: 'AI' }));
        await user.click(screen.getByRole('button', { name: 'Accept' }));
        await screen.findByText('2 of 2 decided');
        await user.click(screen.getByRole('button', { name: 'Finish with AI set' }));
        expect(await screen.findByText('Preparation finished')).toBeInTheDocument();
        const done = fetchMock.mock.calls.find(([url]) =>
          String(url).endsWith('finish-preparation'),
        );
        expect(JSON.parse(String(done?.[1]?.body))).toEqual({
          recommendation_set: 'ai',
          confirm_warnings: false,
        });
      });

      it('does not take the place of a Rules set with decisions', async () => {
        setup({
          agent: ready(),
          rules: sessionRecommendations({
            items: sessionRecommendations().items.map((c) => ({ ...c, decision: 'accepted' })),
          }),
        });
        expect(await screen.findByRole('button', { name: 'Rules' })).toHaveAttribute(
          'aria-pressed',
          'true',
        );
        expect(screen.getByRole('button', { name: 'Finish with Rules set' })).toBeEnabled();
      });

      it('says when AI did not answer; the same wish can be sent again', async () => {
        const bodies: unknown[] = [];
        setup({
          agent: agentState({ run: agentRun({ status: 'timeout', wish: 'Front split today' }) }),
          ask: (body) => {
            bodies.push(body);
            return jsonResponse(
              { error: { code: 'too_many_requests', message: 'Too many requests. Try later.' } },
              429,
            );
          },
        });
        expect(
          await screen.findByRole('heading', { name: 'AI did not answer in time' }),
        ).toBeInTheDocument();
        expect(screen.getByText('Nothing is lost: the Rules set is complete.')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Finish preparation' })).toBeInTheDocument();
        await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
        expect(bodies).toEqual([{ wish: 'Front split today', confirm_replace: false }]);
        expect(await screen.findByRole('alert')).toHaveTextContent('Too many requests');
      });

      it('asks before a new AI set resets the decisions on the present one', async () => {
        const bodies: unknown[] = [];
        const server: Parameters<typeof setup>[0] = {
          agent: ready(),
          ai: aiRecommendations({
            items: aiRecommendations().items.map((c) => ({ ...c, decision: 'accepted' })),
          }),
          ask: (body) => {
            bodies.push(body);
            server.agent = agentState({ has_set: true, run: agentRun({ id: 10 }) });
            return jsonResponse(server.agent, 202);
          },
        };
        setup(server);
        await userEvent.click(await screen.findByRole('button', { name: 'Ask AI again' }));
        const field = screen.getByLabelText(/Anything AI should consider/);
        expect(field).toHaveFocus();
        await userEvent.type(field, 'Shorter');
        await userEvent.click(screen.getByRole('button', { name: 'Ask AI' }));
        expect(bodies).toEqual([]);
        const dialog = within(screen.getByRole('dialog', { name: 'Ask AI for a new set?' }));
        expect(dialog.getByText(/Your 2 decisions on it will be reset/)).toBeInTheDocument();
        await userEvent.click(dialog.getByRole('button', { name: 'Ask AI again' }));
        expect(bodies).toEqual([{ wish: 'Shorter', confirm_replace: true }]);
        expect(
          await screen.findByRole('heading', { name: 'AI is preparing its set' }),
        ).toBeInTheDocument();
      });

      it('shows the set the class used after the preparation', async () => {
        const fetchMock = setup({
          agent: agentState(),
          session: closed({
            status: 'reviewed',
            display_status: 'ready',
            recommendation_set: 'ai',
          }),
          ai: aiRecommendations({
            items: aiRecommendations().items.map((c) => ({ ...c, decision: 'accepted' })),
          }),
        });
        expect(await screen.findByText('Seated Hamstring Stretch – Static')).toBeInTheDocument();
        expect(screen.queryByText('Suggestions from')).not.toBeInTheDocument();
        expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/agent'))).toBe(false);
      });
    });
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
