// End-to-end: the history of a group (US6.2) on the test data. "Tuesday evening" of the
// demo coach has two completed classes: S1 (8 present, 6 check-ins, knee 4 of 8) and
// S5 (6 present, 6 check-ins, poor sleep 2 of 6). Read only: other flows are not affected.
import { expect, test } from '@playwright/test';

test('US6.2: from a past session to the history of its group and back to a class', async ({
  page,
}, testInfo) => {
  await page.goto('/sessions/1');
  await page.getByRole('link', { name: 'Group history' }).click();

  await expect(page.getByRole('heading', { name: 'Tuesday evening' })).toBeVisible();
  const totals = page.getByRole('region', { name: 'Totals' });
  await expect(totals).toContainText('2classes completed');
  await expect(totals).toContainText('86%check in');
  await expect(page.getByRole('region', { name: 'What repeats' })).toContainText('Knee1 of 2 classes');

  // counts and accepted changes, no single answer
  await expect(page.getByText('8 present · 6 checked in')).toBeVisible();
  await expect(page.getByText(/Knee 4 of 8/)).toBeVisible();
  await expect(
    page.getByText('Quadriceps Stretch – Half-Kneeling – Static → Quadriceps Stretch – Standing – Static'),
  ).toBeVisible();

  // the narrowest supported phone: no horizontal scroll
  if (testInfo.project.name === 'phone') await page.setViewportSize({ width: 360, height: 780 });
  const [content, visible] = await page.evaluate(() => [
    document.documentElement.scrollWidth,
    document.documentElement.clientWidth,
  ]);
  expect(content).toBeLessThanOrEqual(visible);
  await page.screenshot({ path: `reports/group-history-${testInfo.project.name}.png`, fullPage: true });

  await page.getByRole('link', { name: /Hips and hamstrings/ }).click();
  await expect(page).toHaveURL(/\/sessions\/1$/);
});
