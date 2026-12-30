// End-to-end: from the closed check-in to the completed class, with the real
// backend, the imported library and the test data. US4.1–US4.3 recommendations
// on "Prepare for class", US5.1 decisions with Undo and "Finish preparation",
// US5.2 the class view and "Finish class". The session and the anonymous
// check-ins are created through the API (the check-in form has its own flow in
// sessions.spec.ts); everything the coach does runs in the browser. Each project
// (desktop, phone) creates its own sessions. The AI set has no language model here:
// its answers are the only ones the browser gets from the test (page.route), built
// from the real Rules set.
import { expect, test, type APIRequestContext } from '@playwright/test';

/** Body areas of the check-in form (db/03_reference_data.sql). */
const LOWER_BACK = 6;
const PELVIS_HIPS = 8;
const KNEE = 9;

/** Writes of the coach need the Origin of the app (CSRF check). */
function origin(baseURL: string | undefined) {
  return { headers: { Origin: baseURL ?? '' } };
}

async function newSession(
  request: APIRequestContext,
  baseURL: string | undefined,
  group: string,
): Promise<{ id: number; checkin_token: string }> {
  const startsAt = new Date(Date.now() + 2 * 86_400_000).toISOString();
  const created = await request.post('/api/v1/sessions', {
    data: { plan_id: 1, group_name: group, starts_at: startsAt },
    ...origin(baseURL),
  });
  expect(created.status()).toBe(201);
  return created.json();
}

test.describe('Class preparation and class view', () => {
  test('US4.1–US5.2: decide the recommendations, finish the preparation, teach and finish the class', async ({
    page,
    request,
    baseURL,
  }, testInfo) => {
    const group = `E2E class ${testInfo.project.name}`;
    const session = await newSession(request, baseURL, group);
    // 7 anonymous answers: hips 4, knee 3, low energy 2, poor sleep 1, lower back 1
    const answers = [
      [PELVIS_HIPS, KNEE],
      [PELVIS_HIPS],
      [PELVIS_HIPS, KNEE],
      [PELVIS_HIPS],
      [KNEE, LOWER_BACK],
      [],
      [],
    ];
    for (const [i, discomfort] of answers.entries()) {
      const sent = await request.post(`/api/v1/checkin/${session.checkin_token}`, {
        data: { energy: i < 2 ? 'low' : 'normal', poor_sleep: i === 3, discomfort, language: 'en' },
      });
      expect(sent.status()).toBe(204);
    }

    // US3.5 in the browser: close with 8 people present
    await page.goto(`/sessions/${session.id}`);
    await page.getByRole('button', { name: 'Close check-in' }).click();
    const close = page.getByRole('dialog', { name: 'Close check-in' });
    await close.getByRole('button', { name: 'One more' }).click();
    await close.getByRole('button', { name: 'Close check-in' }).click();

    // US4.1–US4.3: the cards in the class plan, without rule codes
    await expect(page.getByRole('heading', { level: 1, name: 'Prepare for class' })).toBeVisible();
    const progress = page.getByText(/^\d+ of \d+ decided$/);
    await expect(progress).toBeVisible();
    const total = Number((await progress.textContent())?.match(/of (\d+)/)?.[1]);
    expect(total).toBeGreaterThan(0);
    await expect(page.getByText('Replacement for everyone').first()).toBeVisible();
    await expect(page.getByText(/Pelvis and hips · 4 of 8/).first()).toBeVisible();
    await expect(page.getByText(/\bBR\d/)).toHaveCount(0);
    // each fact once: the numbers and names are not repeated in the explanation
    await expect(page.locator('.rec-card__why').first()).toBeVisible();
    await expect(page.locator('.rec-card__why', { hasText: /reported|"/ })).toHaveCount(0);
    // no line is wider than its card (the trigger line with three factors)
    const tooWide = await page
      .locator('.rec-card__trigger, .rec-card__box, .rec-card__why')
      .evaluateAll((blocks) => blocks.filter((b) => b.scrollWidth > b.clientWidth).length);
    expect(tooWide).toBe(0);
    await page.screenshot({
      path: `reports/prepare-${test.info().project.name}.png`,
      fullPage: true,
    });
    // two blocks: the exercise of the plan and the proposed one
    await expect(page.locator('.rec-card--alternative .rec-card__label').first()).toHaveText(
      'In your plan',
    );
    await expect(page.getByText('+ Also show to the group').first()).toBeVisible();
    await expect(page.getByText('Replace with').first()).toBeVisible();
    const finish = page.getByRole('button', { name: 'Finish preparation' });
    await expect(finish).toBeDisabled();

    // "Only changes" hides the items without a card
    await page.getByRole('button', { name: 'Only changes' }).click();
    await expect(page.getByText('Neck Circles – Dynamic')).toHaveCount(0);
    await page.getByRole('button', { name: 'Full plan' }).click();
    await expect(page.getByText('Neck Circles – Dynamic')).toBeVisible();

    // the button of an advice stays on one line at 360 px
    const usual = page.viewportSize()!;
    if (test.info().project.name === 'phone')
      await page.setViewportSize({ width: 360, height: usual.height });
    const remind = page.getByRole('button', { name: 'Remind in class' }).first();
    const skip = page.getByRole('button', { name: 'Skip' }).first();
    const lines = await remind.evaluate((el) => {
      const text = document.createRange();
      text.selectNodeContents(el);
      return new Set([...text.getClientRects()].map((r) => Math.round(r.top))).size;
    });
    expect(lines).toBe(1);
    await skip.scrollIntoViewIfNeeded();
    await page.screenshot({ path: `reports/remind-${test.info().project.name}.png` });
    await page.setViewportSize(usual);

    // US5.1: a decision can be undone until the preparation is finished
    await page
      .getByRole('button', { name: /^(Accept|Remind in class)$/ })
      .first()
      .click();
    await expect(page.getByText(`1 of ${total} decided`)).toBeVisible();
    await page
      .getByRole('button', { name: /^Undo the decision on / })
      .first()
      .click();
    await expect(page.getByText(`0 of ${total} decided`)).toBeVisible();

    // a skipped advice does not ask to keep it in mind any more
    const advice = await page.getByText('Keep in mind').count();
    await page.getByRole('button', { name: 'Skip' }).first().click();
    await expect(page.getByText('Reminder skipped')).toBeVisible();
    await expect(page.getByText('Keep in mind')).toHaveCount(advice - 1);
    await page
      .getByText('Reminder skipped')
      .evaluate((el) => el.scrollIntoView({ block: 'center' }));
    await page.screenshot({ path: `reports/skipped-${test.info().project.name}.png` });
    await page
      .getByRole('button', { name: /^Undo the decision on / })
      .first()
      .click();
    await expect(page.getByText(`0 of ${total} decided`)).toBeVisible();

    // accept every card (warnings: "Remind in class")
    for (let decided = 1; decided <= total; decided += 1) {
      await page
        .getByRole('button', { name: /^(Accept|Remind in class)$/ })
        .first()
        .click();
      await expect(page.getByText(`${decided} of ${total} decided`)).toBeVisible();
    }
    await expect(finish).toBeEnabled();
    // numbers stand on the first line of the names, and all names start at one place
    const rows = await page.locator('.prep-item, .rec-done').evaluateAll((items) =>
      items.map((item) => {
        const box = (selector: string) => {
          const text = document.createRange();
          text.selectNodeContents(item.querySelector(selector)!.firstChild!);
          return text.getClientRects()[0];
        };
        const number = box('.locked-item__number');
        const name = box('.locked-item__name, .rec-done__name');
        return { offset: Math.abs(number.bottom - name.bottom), left: Math.round(name.left) };
      }),
    );
    expect(Math.max(...rows.map((r) => r.offset))).toBeLessThan(3);
    expect(new Set(rows.map((r) => r.left)).size).toBe(1);
    // tag, decision and Undo share one line, also at 360 px
    if (test.info().project.name === 'phone')
      await page.setViewportSize({ width: 360, height: usual.height });
    const wrapped = await page.locator('.rec-done__meta').evaluateAll(
      (metas) =>
        metas.filter((meta) => {
          const boxes = [...meta.children].map((c) => c.getBoundingClientRect());
          return Math.max(...boxes.map((b) => b.top)) >= Math.min(...boxes.map((b) => b.bottom));
        }).length,
    );
    expect(wrapped).toBe(0);
    await page.screenshot({
      path: `reports/decided-${test.info().project.name}.png`,
      fullPage: true,
    });
    await page.setViewportSize(usual);
    // a decided card keeps the repetitions
    for (const card of await page.locator('.rec-done').all())
      await expect(card.locator('.rec-card__reps').first()).toHaveText(/^\d+ reps?/);
    await page.screenshot({
      path: `reports/prepared-${test.info().project.name}.png`,
      fullPage: true,
    });
    await finish.click();
    // the candidates keep BR1–BR8 for any decisions: normally nothing new to confirm
    const warnings = page.getByRole('dialog', { name: /^Finish with/ });
    if (await warnings.isVisible().catch(() => false)) {
      await warnings.getByRole('button', { name: 'Finish anyway' }).click();
    }

    // US5.2: the class view with the decisions, no participant data
    await expect(page).toHaveURL(new RegExp(`/sessions/${session.id}/class$`));
    await expect(page.getByRole('heading', { level: 1, name: group })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Main part' })).toBeVisible();
    await expect(page.getByText(/ of 8/)).toHaveCount(0);
    await expect(
      page.getByText(/If you don’t, it finishes automatically at \d\d:\d\d/),
    ).toBeVisible();

    // "Finish class": a confirmation first, "Keep going" changes nothing
    await page.getByRole('button', { name: 'Finish class' }).click();
    const confirm = page.getByRole('dialog', { name: 'Finish this class?' });
    await confirm.getByRole('button', { name: 'Keep going' }).click();
    await expect(confirm).toHaveCount(0);
    await page.getByRole('button', { name: 'Finish class' }).click();
    await page
      .getByRole('dialog', { name: 'Finish this class?' })
      .getByRole('button', { name: 'Finish class' })
      .click();
    await expect(page.getByRole('heading', { name: 'Class completed' })).toBeVisible();

    // the session is completed and its plan stays readable
    await page.goto(`/sessions/${session.id}`);
    await expect(page.getByText('Completed')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Class plan as taught' })).toBeVisible();
  });

  test('US4.4, US4.5: ask AI with a wish, compare its set with Rules', async ({
    page,
    request,
    baseURL,
  }, testInfo) => {
    const session = await newSession(request, baseURL, `E2E AI ${testInfo.project.name}`);
    for (const discomfort of [[PELVIS_HIPS], [PELVIS_HIPS, KNEE], [KNEE], []]) {
      const sent = await request.post(`/api/v1/checkin/${session.checkin_token}`, {
        data: { energy: 'normal', poor_sleep: false, discomfort, language: 'en' },
      });
      expect(sent.status()).toBe(204);
    }
    const closed = await request.post(`/api/v1/sessions/${session.id}/close`, {
      data: { participants_present: 4 },
      ...origin(baseURL),
    });
    expect(closed.status()).toBe(200);

    // no language model: the page is complete without AI (NFR9)
    const url = `/api/v1/sessions/${session.id}`;
    const state = await (await request.get(`${url}/agent`)).json();
    expect(state).toEqual({ is_available: false, has_set: false, run: null });
    await page.goto(`/sessions/${session.id}`);
    await expect(page.getByRole('button', { name: 'Finish preparation' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Ask AI' })).toHaveCount(0);

    const rules = await (await request.get(`${url}/recommendations`)).json();
    const differs = rules.items.findIndex((c: { candidate: unknown }) => c.candidate);
    const ai = {
      ...rules,
      set: 'ai',
      items: rules.items.map((c: { id: number; candidate: { id: number } }, i: number) => ({
        ...c,
        id: c.id + 100_000,
        candidate:
          i === differs
            ? { ...c.candidate, name: 'Supine Figure Four Stretch – Static' }
            : c.candidate,
        explanation: 'It works the same muscles on the mat, so nobody has to stand up in between.',
        explanation_source: 'llm',
        same_as_rules: i !== differs,
        rules_candidate: i === differs ? c.candidate : null,
      })),
      agent: {
        wish: 'I want everyone to stay on the mat',
        wish_answer: 'Most of the suggested exercises are done sitting or lying.',
        notes: ['Two people mentioned the knee: keep an eye on them in the lunges.'],
      },
    };
    const run = {
      id: 1,
      wish: null as string | null,
      started_at: '2026-12-30T10:00:00Z',
      finished_at: null,
      status: '',
      steps: [] as unknown[],
    };
    let agent = { is_available: true, has_set: false, run: null as typeof run | null };
    await page.route(`**${url}/agent`, async (route) => {
      if (route.request().method() === 'POST') {
        const { wish } = route.request().postDataJSON();
        const steps = ['get_group_report', 'get_allowed_exercises'].map((tool) => ({
          tool,
          is_error: false,
        }));
        agent = { ...agent, run: { ...run, wish, status: 'running', steps } };
      }
      await route.fulfill({ json: agent });
    });
    await page.route(`**${url}/recommendations?set=ai`, (route) => route.fulfill({ json: ai }));

    const narrow = async () => {
      const wide = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(wide).toBe(0);
    };
    const phone = testInfo.project.name === 'phone';
    await page.setViewportSize(phone ? { width: 360, height: 780 } : { width: 1440, height: 900 });
    const shot = (name: string) =>
      page.screenshot({ path: `reports/ai-${name}-${testInfo.project.name}.png`, fullPage: true });

    await page.reload();
    const wish = page.getByLabel(/Anything AI should consider/);
    await expect(wish).toBeVisible();
    await narrow();
    await shot('ask');
    await wish.fill('I want everyone to stay on the mat');
    await page.getByRole('button', { name: 'Ask AI' }).click();
    await expect(page.getByRole('heading', { name: 'AI is preparing its set' })).toBeVisible();
    await expect(page.getByText('Checking the set against the plan rules')).toBeVisible();
    await shot('working');

    agent = { ...agent, has_set: true, run: { ...run, status: 'done' } };
    await expect(page.getByRole('button', { name: 'AI', exact: true })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expect(page.getByText(/1 of \d+ suggestions differs from Rules/)).toBeVisible();
    await expect(page.getByText('Different from Rules')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Finish with AI set' })).toBeDisabled();
    await expect(page.getByText(/\bBR\d/)).toHaveCount(0);
    await narrow();
    await shot('ready');
    await page.getByRole('button', { name: 'Rules', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Finish with Rules set' })).toBeVisible();
    await expect(page.getByText('AI-written')).toHaveCount(0);

    agent = { is_available: true, has_set: false, run: { ...run, status: 'timeout' } };
    await page.reload();
    await expect(page.getByRole('heading', { name: 'AI did not answer in time' })).toBeVisible();
    await narrow();
    await shot('failed');
  });

  test('US5.2: a class without check-ins is finished with the number of people who came', async ({
    page,
    request,
    baseURL,
  }, testInfo) => {
    const group = `E2E no check-ins ${testInfo.project.name}`;
    const session = await newSession(request, baseURL, group);

    // the class view opens before the check-in is closed: the plan itself
    await page.goto(`/sessions/${session.id}`);
    await page.getByRole('link', { name: 'Open class view' }).click();
    await expect(page.getByRole('heading', { name: 'Warm-up' })).toBeVisible();
    await expect(page.getByText(/Two versions/)).toHaveCount(0);

    await page.getByRole('button', { name: 'Finish class' }).click();
    const sheet = page.getByRole('dialog', { name: 'How many people came?' });
    await sheet.getByLabel('People at the class').fill('5');
    await sheet.getByRole('button', { name: 'Finish class' }).click();
    await expect(page.getByRole('heading', { name: 'Class completed' })).toBeVisible();
    await expect(page.getByText(`${group} · Hips and hamstrings.`, { exact: false })).toBeVisible();

    // completed: no more check-ins
    const form = await request.get(`/api/v1/checkin/${session.checkin_token}`);
    expect((await form.json()).status).toBe('closed');
  });
});
