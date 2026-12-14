// End-to-end: the exercise library through the browser, with the real
// backend and the imported library in PostgreSQL (no stubs).
import { expect, test } from '@playwright/test';

test.describe('Exercise library', () => {
  test('the coach searches for an exercise and opens its card', async ({ page }) => {
    // the start page is Sessions; the library is one of the main sections
    await page.goto('/');
    await expect(page).toHaveURL(/\/sessions$/);
    await page
      .getByRole('navigation', { name: 'Main navigation' })
      .getByRole('link', { name: 'Library' })
      .click();
    await expect(page).toHaveURL(/\/exercises$/);
    await expect(page.getByRole('heading', { level: 1, name: 'Library' })).toBeVisible();

    // the whole active library is listed
    const rows = page.locator('tbody tr');
    await expect(rows.first()).toBeVisible();
    expect(await rows.count()).toBeGreaterThan(50);

    // search by name
    await page.getByLabel('Search by name').fill('Ankle Circles');
    await page.getByRole('button', { name: 'Apply' }).click();
    await expect(rows).toHaveCount(2);

    // the card with joints and the variation graph
    await page.getByRole('link', { name: 'Ankle Circles – Seated' }).click();
    await expect(page).toHaveURL(/\/exercises\/\d+$/);
    await expect(
      page.getByRole('heading', { level: 1, name: 'Ankle Circles – Seated' }),
    ).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Joints' })).toBeVisible();
    await expect(page.getByRole('heading', { name: /^Variations/ })).toBeVisible();
  });

  test('the coach filters by difficulty and opens a family', async ({ page }) => {
    await page.goto('/exercises');

    // only hard exercises after the filter
    await page.getByLabel('Difficulty').selectOption('3');
    await page.getByRole('button', { name: 'Apply' }).click();
    const difficulties = page.locator('tbody td[data-label="Difficulty"]');
    await expect
      .poll(async () => [...new Set(await difficulties.allTextContents())])
      .toEqual(['Hard']);

    // families tab of the library, then the exercises of one family
    await page
      .getByRole('navigation', { name: 'Library' })
      .getByRole('link', { name: 'Families' })
      .click();
    await expect(page).toHaveURL(/\/families$/);
    await page.getByRole('button', { name: /^ankle mobility/ }).click();
    await expect(page).toHaveURL(/\/exercises$/);
    await expect(page.getByRole('link', { name: 'Ankle Circles – Seated' })).toBeVisible();
  });
});
