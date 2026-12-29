// End-to-end: one class from the coach's and the participants' side, with the
// real backend and the test data (plan 6 "Ankles and calves" is ready).
// US3.1 create a session, US3.2 link and QR code, US3.3 anonymous check-in in
// Russian with the browser flag, US3.4 group counts only, US3.5 close the
// check-in with the number present. Each project (desktop, phone) creates its
// own session; participants use their own browser contexts (own localStorage).
import { expect, test } from '@playwright/test';

/** Tomorrow in the studio time zone, as the value of <input type="date">. */
function studioTomorrow(): string {
  const today = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Europe/Vilnius',
  }).format(new Date());
  const [y, m, d] = today.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10);
}

test.describe('Sessions and check-in', () => {
  test('US3.1–US3.5: create a session, check in anonymously, close and read the counts', async ({
    page,
    browser,
  }, testInfo) => {
    const group = `E2E group ${testInfo.project.name}`;

    // US3.1: the coach creates a session from a ready plan
    await page.goto('/sessions');
    await page.getByRole('button', { name: /New session/ }).click();
    const form = page.getByRole('dialog', { name: 'New session' });
    await form.getByLabel('Date').fill(studioTomorrow());
    await form.getByLabel('Start time').fill('10:00');
    await form.getByLabel('Group', { exact: true }).fill(group);
    await form.getByRole('button', { name: /^Plan/ }).click();
    const picker = page.getByRole('dialog', { name: 'Choose a plan' });
    await picker.getByLabel('Search plans by name').fill('Ankles');
    await picker
      .getByRole('button', { name: /^Ankles and calves/ })
      .first()
      .click();
    await page
      .getByRole('dialog', { name: 'New session' })
      .getByRole('button', { name: 'Create session' })
      .click();
    await expect(page).toHaveURL(/\/sessions\/\d+$/);
    await expect(page.getByRole('heading', { level: 1, name: group })).toBeVisible();

    // US3.2: the link and its QR code, also full screen (no group name there)
    const link = (await page.locator('.share-card .link-box').textContent())?.trim() ?? '';
    expect(link).toMatch(/\/c\/[A-Za-z0-9_-]{43}$/);
    await expect(page.getByRole('img', { name: 'QR code of the check-in link' })).toBeVisible();
    await page.getByRole('link', { name: 'Show QR' }).click();
    await expect(page.getByRole('heading', { name: 'Scan to check in' })).toBeVisible();
    await expect(page.getByText(group)).toHaveCount(0);
    await page.keyboard.press('Escape');
    await expect(page.getByRole('heading', { level: 1, name: group })).toBeVisible();
    const counter = page.getByRole('region', { name: 'Check-ins' });
    await expect(counter).toContainText('0');

    // US3.3: a participant answers in Russian on a phone, without an account
    const phone = await browser.newContext({
      locale: 'ru-RU',
      viewport: { width: 360, height: 800 },
    });
    const participant = await phone.newPage();
    await participant.goto(link);
    await expect(participant.getByRole('heading', { name: 'Как вы сегодня?' })).toBeVisible();
    await expect(participant.getByText(group)).toHaveCount(0); // never the group
    await expect(participant.getByText(/Это не\sмедицинский совет/)).toBeVisible();
    await participant.getByText('Низкая').click();
    await participant.getByText('Колено').click();
    await participant.getByRole('switch', { name: 'Плохо спал(а) этой ночью' }).check();
    await participant.getByRole('button', { name: 'Отправить' }).click();
    await expect(participant.getByRole('heading', { name: 'Спасибо!' })).toBeVisible();
    // the same browser again: only the flag answers (AC2)
    await participant.reload();
    await expect(participant.getByRole('heading', { name: 'Вы уже отметились' })).toBeVisible();

    // the coach's counter follows (polled every 5 s)
    await expect(counter).toContainText('1');

    // US3.5: close with the number present (default = the check-ins)
    await page.getByRole('button', { name: 'Close check-in' }).click();
    const close = page.getByRole('dialog', { name: 'Close check-in' });
    await expect(close.getByLabel('People at the class')).toHaveValue('1');
    await close.getByRole('button', { name: 'Close check-in' }).click();

    // US3.4: group counts only
    const summary = page.getByRole('region', { name: 'Check-in summary' });
    await expect(summary.getByRole('listitem')).toHaveText([
      /Knee\s*1 of 1/,
      /Low energy\s*1 of 1/,
      /Poor sleep\s*1 of 1/,
    ]);

    // a late participant finds the check-in closed
    const late = await browser.newContext({ locale: 'en-GB' });
    const latePage = await late.newPage();
    await latePage.goto(link);
    await expect(latePage.getByRole('heading', { name: 'The check-in is closed' })).toBeVisible();
    await phone.close();
    await late.close();
  });
});
