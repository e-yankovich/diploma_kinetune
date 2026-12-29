// End-to-end: line breaks of the texts on phones, in Chromium and in WebKit (the
// engine of every iPhone browser). A text of several lines does not end with a
// single word, and no line of the Russian form ends with a preposition. The API
// of the public form is stubbed: only the layout is checked.
import { expect, test, type Page } from '@playwright/test';

const WIDTHS = [360, 375, 390, 393, 412, 430];
const TOKEN = 'A'.repeat(43);
const DANGLING = /(^|\s)(в|к|с|и|о|у|на|по|не|за|от|до|из|a|an|the|to|of)$/i;

const form = {
  status: 'open',
  coach_name: 'Evgeniya',
  starts_at: '2026-12-28T20:00:00Z',
  body_areas: [{ id: 1, code: 'knee', name_en: 'Knee', name_ru: 'Колено' }],
};

/** The visible lines of every text block that takes more than one line. */
function linesOf(page: Page, selector: string): Promise<string[][]> {
  return page.locator(selector).evaluateAll((blocks) =>
    blocks
      .map((block) => {
        const lines: { top: number; text: string }[] = [];
        const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
          for (const match of (node.textContent ?? '').matchAll(/\S+/g)) {
            const range = document.createRange();
            range.setStart(node, match.index);
            range.setEnd(node, match.index + match[0].length);
            const rect = range.getBoundingClientRect();
            if (rect.height === 0) continue;
            const last = lines[lines.length - 1];
            if (last && Math.abs(last.top - rect.top) < 8) last.text += ` ${match[0]}`;
            else lines.push({ top: rect.top, text: match[0] });
          }
        }
        return lines.map((line) => line.text);
      })
      .filter((lines) => lines.length > 1),
  );
}

function ugly(lines: string[], dangling: boolean): boolean {
  const last = lines[lines.length - 1];
  return !last.includes(' ') || (dangling && lines.some((line) => DANGLING.test(line)));
}

// older phones do not know text-wrap: there only the non-breaking spaces work
const CASES = [
  { engine: 'chromium', evenLines: true },
  { engine: 'webkit', evenLines: true },
  { engine: 'webkit', evenLines: false },
] as const;

for (const { engine, evenLines } of CASES) {
  test(`the participant's texts break well (${engine}${evenLines ? '' : ', no text-wrap'})`, async ({
    playwright,
  }, testInfo) => {
    test.skip(testInfo.project.name !== 'phone', 'phone widths only');
    const browser = await playwright[engine].launch();
    const found: string[] = [];
    for (const language of ['en', 'ru']) {
      for (const view of ['form', 'closed', 'already', 'unknown', 'error'] as const) {
        const context = await browser.newContext({
          baseURL: testInfo.project.use.baseURL,
          locale: language === 'ru' ? 'ru-RU' : 'en-GB',
          viewport: { width: 360, height: 800 },
        });
        const page = await context.newPage();
        await page.route('**/api/v1/checkin/**', (route) => {
          if (view === 'unknown')
            return route.fulfill({
              status: 404,
              json: { error: { code: 'not_found', message: 'x' } },
            });
          if (view === 'error')
            return route.fulfill({
              status: 503,
              json: { error: { code: 'service_unavailable', message: 'x' } },
            });
          if (route.request().method() === 'POST') return route.fulfill({ status: 204 });
          return route.fulfill({
            json: { ...form, status: view === 'closed' ? 'closed' : 'open' },
          });
        });
        await page.goto(`/c/${TOKEN}`);
        if (!evenLines) await page.addStyleTag({ content: '* { text-wrap: wrap !important; }' });
        await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
        if (view === 'unknown')
          await expect(page.getByRole('heading', { name: /^(This link|Ссылка)/ })).toBeVisible();
        const measure = async (name: string) => {
          for (const width of WIDTHS) {
            await page.setViewportSize({ width, height: 800 });
            for (const lines of await linesOf(page, 'h1, p, legend, .checkin-sleep__label'))
              if (ugly(lines, true))
                found.push(`${language} ${name} ${width}: ${lines.join(' / ')}`);
          }
        };
        await measure(view);
        if (view === 'already') {
          await page.locator('.energy-option').first().click();
          await page.locator('.area-chip').first().click();
          await page.locator('button[type=submit]').click();
          await expect(page.locator('.checkin-message')).toBeVisible();
          await measure('thanks');
          await page.reload();
          if (!evenLines) await page.addStyleTag({ content: '* { text-wrap: wrap !important; }' });
          await expect(page.locator('.checkin-message')).toBeVisible();
          await measure('already');
          await page.setViewportSize({ width: 393, height: 700 });
          if (evenLines)
            await page.screenshot({ path: `reports/already-${language}-${engine}.png` });
        }
        await context.close();
      }
    }
    await browser.close();
    expect(found).toEqual([]);
  });
}

test('the coach pages break well on a phone', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'phone widths only');
  const found: string[] = [];
  for (const path of ['/about', '/rules', '/sessions', '/settings']) {
    await page.goto(path);
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 800 });
      for (const lines of await linesOf(page, 'main h1, main h2, main h3, main p, main dd'))
        if (ugly(lines, false)) found.push(`${path} ${width}: ${lines.join(' / ')}`);
    }
  }
  expect(found).toEqual([]);
});
