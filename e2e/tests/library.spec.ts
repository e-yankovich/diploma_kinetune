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
    await expect(page).toHaveURL(/\/library\/exercises$/);
    await expect(page.getByRole('heading', { level: 1, name: 'Library' })).toBeVisible();

    // 20 exercises at a time; "Show more" loads the next 20
    const rows = page.locator('tbody tr');
    await expect(rows).toHaveCount(20);
    await page.getByRole('button', { name: /^Show more · \d+ left$/ }).click();
    await expect(rows).toHaveCount(40);

    // the search applies by itself after a short pause (no Apply button)
    await page.getByLabel('Search by name').fill('Ankle Circles');
    await expect(rows).toHaveCount(2);

    // the card with joints, the easier/harder versions and the families
    await page.getByRole('link', { name: 'Ankle Circles – Standing' }).click();
    await expect(page).toHaveURL(/\/library\/exercises\/\d+$/);
    await expect(
      page.getByRole('heading', { level: 1, name: 'Ankle Circles – Standing' }),
    ).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Muscles and joints' })).toBeVisible();

    // US1.3: an easier version opens its own card
    await page
      .getByRole('list', { name: 'Easier versions' })
      .getByRole('link', { name: /Ankle Circles – Seated/ })
      .click();
    await expect(
      page.getByRole('heading', { level: 1, name: 'Ankle Circles – Seated' }),
    ).toBeVisible();

    // a family chip opens the list of that family
    await page.getByRole('button', { name: 'Exercises of the family ankle mobility' }).click();
    await expect(page).toHaveURL(/\/library\/exercises$/);
    await expect(page.getByRole('combobox', { name: 'Family', exact: true })).not.toHaveValue('');
  });

  test('US1.2 AC1: the coach finds static exercises for the knee', async ({ page }) => {
    await page.goto('/library/exercises');
    await expect(page.locator('tbody tr')).toHaveCount(20);

    await page.getByLabel('Body part').selectOption({ label: 'Knee' });
    await page.getByLabel('Mode').selectOption('static');

    // only static exercises are left, fewer than the whole library
    const modes = page.locator('tbody td[data-label="Mode"]');
    await expect.poll(async () => [...new Set(await modes.allTextContents())]).toEqual(['Static']);
    await expect(page.getByText(/^\d+ exercises?$/)).not.toHaveText(/^9\d exercises$/);

    // "Reset filters" brings the whole library back
    await page.getByRole('button', { name: 'Reset filters' }).click();
    await expect(page.getByLabel('Mode')).toHaveValue('');
    await expect(page.getByRole('button', { name: /^Show more/ })).toBeVisible();
  });

  test('the coach sorts, filters by difficulty and opens a family', async ({ page, isMobile }) => {
    // the old address still works
    await page.goto('/exercises');
    await expect(page).toHaveURL(/\/library\/exercises$/);

    // easy exercises first: the table header, on a phone the "Sort" pill
    const difficulties = page.locator('tbody td[data-label="Difficulty"]');
    const shown = async () => [...new Set(await difficulties.allTextContents())];
    await expect.poll(async () => (await shown()).length).toBeGreaterThan(1);
    if (isMobile) await page.getByLabel('Sort').selectOption('difficulty');
    else await page.getByRole('button', { name: 'Difficulty' }).click();
    await expect.poll(shown).toEqual(['Easy']);

    // only hard exercises after the filter, applied at once
    await page.getByLabel('Difficulty').selectOption('3');
    await expect.poll(shown).toEqual(['Hard']);

    // families tab of the library, then the exercises of one family
    await page
      .getByRole('navigation', { name: 'Library' })
      .getByRole('link', { name: 'Families' })
      .click();
    await expect(page).toHaveURL(/\/library\/families$/);
    await page.getByLabel('Search families').fill('ankle');
    await page.getByRole('button', { name: 'ankle mobility' }).click();
    await expect(page).toHaveURL(/\/library\/exercises$/);
    await expect(page.getByRole('link', { name: 'Ankle Circles – Seated' })).toBeVisible();
  });
});
