// End-to-end: the coach logs in through the login page and logs out in
// Settings (NFR5 from the browser side). Runs without the shared session.
import { expect, test } from '@playwright/test';
import { COACH_EMAIL, COACH_PASSWORD } from './coach';

test.use({ storageState: { cookies: [], origins: [] } });

test.describe('Login', () => {
  test('a coach screen asks for the login, returns after it, and Log out ends the session', async ({
    page,
  }) => {
    await page.goto('/plans');
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole('heading', { name: 'Log in', level: 1 })).toBeVisible();

    // one wrong attempt (the lock comes after 5 per e-mail in 15 min)
    await page.getByLabel('Email').fill(COACH_EMAIL);
    await page.getByLabel('Password', { exact: true }).fill('not-the-password');
    await page.getByRole('button', { name: 'Log in' }).click();
    await expect(page.getByRole('alert')).toHaveText(
      'Wrong email or password. Check them and try again.',
    );

    await page.getByLabel('Password', { exact: true }).fill(COACH_PASSWORD);
    await page.getByRole('button', { name: 'Log in' }).click();
    await expect(page).toHaveURL(/\/plans$/);
    await expect(page.getByRole('heading', { name: 'Plans', level: 1 })).toBeVisible();

    // the token is an HttpOnly cookie: page scripts cannot read it
    expect(await page.evaluate(() => document.cookie)).not.toContain('kinetune_session');

    await page.getByRole('link', { name: 'Settings' }).click();
    await expect(page.getByLabel('Email')).toHaveValue(COACH_EMAIL);
    await page.getByRole('button', { name: 'Log out' }).click();
    await expect(page).toHaveURL(/\/login$/);
    await page.goto('/sessions');
    await expect(page).toHaveURL(/\/login$/);
  });
});
