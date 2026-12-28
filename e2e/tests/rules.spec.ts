// End-to-end: the Rules page opens from the main navigation and fits a 360 px phone.
import { expect, test } from '@playwright/test';

test('the coach reads the training rules from the main navigation', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'phone') await page.setViewportSize({ width: 360, height: 780 });
  await page.goto('/sessions');
  await page
    .getByRole('navigation', { name: 'Main navigation' })
    .getByRole('link', { name: 'Rules' })
    .click();
  await expect(page).toHaveURL(/\/rules$/);
  await expect(page.getByRole('heading', { level: 1, name: 'Rules' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Plan check' })).toBeVisible();

  const [content, visible] = await page.evaluate(() => [
    document.documentElement.scrollWidth,
    document.documentElement.clientWidth,
  ]);
  expect(content).toBeLessThanOrEqual(visible);
  await page.screenshot({ path: `reports/rules-${testInfo.project.name}.png`, fullPage: true });
});
