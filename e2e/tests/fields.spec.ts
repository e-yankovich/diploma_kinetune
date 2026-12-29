// End-to-end: on a touch screen every text field and select has text of at least
// 16 px. With smaller text iOS zooms the page in on focus and keeps the zoom.
import { expect, test, type Page } from '@playwright/test';

async function smallFields(page: Page): Promise<string[]> {
  await expect(page.locator('input, select').first()).toBeAttached();
  return page
    .locator('input:not([type=radio], [type=checkbox]), select, textarea')
    .evaluateAll((fields) =>
      fields
        .filter((field) => parseFloat(getComputedStyle(field).fontSize) < 16)
        .map((field) => field.getAttribute('aria-label') || field.id || field.outerHTML),
    );
}

test('fields do not make a phone zoom in', async ({ page, browser }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'touch screens only');
  await page.setViewportSize({ width: 360, height: 780 });
  const paths = [
    '/library/exercises',
    '/library/families',
    '/plans',
    '/plans/new',
    '/sessions?new=1',
    '/settings',
  ];
  for (const path of paths) {
    await page.goto(path);
    expect(await smallFields(page), path).toEqual([]);
    const [content, visible] = await page.evaluate(() => [
      document.documentElement.scrollWidth,
      document.documentElement.clientWidth,
    ]);
    expect(content, path).toBeLessThanOrEqual(visible);
  }

  // the exercise picker and the rows of a plan
  await page.goto('/plans/new');
  await page.getByRole('button', { name: 'Add to the warm-up' }).click();
  await expect(page.getByRole('dialog', { name: 'Add exercise' })).toBeVisible();
  expect(await smallFields(page), 'picker').toEqual([]);

  const guest = await browser.newContext({
    ...testInfo.project.use,
    storageState: { cookies: [], origins: [] },
  });
  const login = await guest.newPage();
  await login.goto('/login');
  await expect(login.getByLabel('Email')).toBeVisible();
  expect(await smallFields(login), '/login').toEqual([]);
  await guest.close();
});
