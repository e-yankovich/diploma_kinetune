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
  await expect(page.getByRole('heading', { name: 'Plan check', exact: true })).toBeVisible();

  // the contents list jumps to a section and marks it
  const contents = page.getByRole('navigation', { name: 'On this page' });
  const link = contents.getByRole('link', { name: 'How a substitute is chosen' });
  await link.click();
  await expect(link).toHaveAttribute('aria-current', 'location');
  await expect(page.getByRole('heading', { name: 'How a substitute is chosen' })).toBeInViewport();
  // no rule codes in the interface
  await expect(page.getByText(/\bBR\d/)).toHaveCount(0);

  const [content, visible] = await page.evaluate(() => [
    document.documentElement.scrollWidth,
    document.documentElement.clientWidth,
  ]);
  expect(content).toBeLessThanOrEqual(visible);
  await page.screenshot({ path: `reports/rules-${testInfo.project.name}.png`, fullPage: true });
});
