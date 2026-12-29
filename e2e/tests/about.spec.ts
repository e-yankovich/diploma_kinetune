// End-to-end: the About page fits 360 px and 1440 px; inactive navigation items are grey.
import { expect, test } from '@playwright/test';

const PRIMARY = 'rgb(28, 28, 26)';
const SECONDARY = 'rgb(94, 93, 88)';

test('the coach opens About from Settings and goes on to the rules', async ({ page }, testInfo) => {
  const phone = testInfo.project.name === 'phone';
  await page.setViewportSize(phone ? { width: 360, height: 780 } : { width: 1440, height: 900 });

  // the current section is dark, the others are grey (text-secondary)
  await page.goto('/sessions');
  const navigation = page.getByRole('navigation', { name: 'Main navigation' });
  await expect(navigation.getByRole('link', { name: 'Sessions' })).toHaveCSS('color', PRIMARY);
  for (const name of ['Plans', 'Library', 'Rules'])
    await expect(navigation.getByRole('link', { name })).toHaveCSS('color', SECONDARY);

  await page.getByRole('link', { name: 'Settings' }).click();
  await page.getByRole('link', { name: 'About Kinetune' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'About Kinetune' })).toBeVisible();
  const [content, visible] = await page.evaluate(() => [
    document.documentElement.scrollWidth,
    document.documentElement.clientWidth,
  ]);
  expect(content).toBeLessThanOrEqual(visible);
  await page.screenshot({ path: `reports/about-${testInfo.project.name}.png`, fullPage: true });

  await page.getByRole('link', { name: 'How the rules work' }).click();
  await expect(page).toHaveURL(/\/rules$/);
});
