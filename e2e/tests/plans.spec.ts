// End-to-end: plans through the browser, with the real backend and the test
// data in PostgreSQL (the demo coach laura@kinetune.test, plan 1 "Hips and hamstrings" is
// locked by its closed sessions). Each project (desktop, phone) builds its own
// plan, so the two runs do not meet.
import { expect, test, type Page } from '@playwright/test';

type PhaseName = 'warm-up' | 'main part' | 'cool-down';

/** Adds an exercise with the "Add" button of a phase: side panel on desktop, full-screen dialog on a phone. */
async function addExercise(page: Page, phone: boolean, phase: PhaseName, name: string) {
  // on a phone the button says only "Add"
  await page
    .getByRole('button', {
      name: new RegExp(`^Add (exercise )?to the ${phase}$`),
    })
    .click();
  const picker = phone
    ? page.getByRole('dialog', { name: 'Add exercise' })
    : page.getByRole('complementary', { name: 'Library' });
  await expect(
    picker.getByRole('group', { name: 'Add to' }).getByRole('button', { pressed: true }),
  ).toHaveText(new RegExp(phase, 'i'));
  await picker.getByLabel('Search exercises').fill(name);
  await picker.getByRole('button', { name: `Add ${name} to the ${phase}` }).click();
  if (phone) await picker.getByRole('button', { name: 'Close' }).click();
}

test.describe('Plans', () => {
  test('US2.1, US2.2: the coach builds a plan, reorders it and finishes it', async ({
    page,
  }, testInfo) => {
    const phone = testInfo.project.name === 'phone';
    const title = `Morning mobility ${testInfo.project.name}`;

    // a new plan is created by the first action: here the name
    await page.goto('/plans');
    await page.getByRole('link', { name: /New plan/ }).click();
    await expect(page).toHaveURL(/\/plans\/new$/);
    await page.getByLabel('Plan name').fill(title);
    await page.getByLabel('Plan name').press('Enter');
    await expect(page).toHaveURL(/\/plans\/\d+$/);
    await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible();

    // exercises from the library with the default reps (dynamic 10, static 2)
    await addExercise(page, phone, 'warm-up', 'Ankle Circles – Seated');
    await addExercise(page, phone, 'warm-up', 'Ankle Circles – Standing');
    await addExercise(page, phone, 'cool-down', "Child's Pose – Static");

    // the picker: the five filters of the library, exercises of the plan are marked with their phase
    if (phone) await page.getByRole('button', { name: 'Add to the main part' }).click();
    const picker = phone
      ? page.getByRole('dialog', { name: 'Add exercise' })
      : page.getByRole('complementary', { name: 'Library' });
    await picker.getByLabel('Search exercises').fill('');
    await expect(picker.getByText(/In plan · Warm-up/)).toHaveCount(2);
    await expect(picker.locator('.filter-pills select')).toHaveCount(5);
    // the count tells that there is more, and "Show more" really brings every exercise
    // (99 of the library's 100: the test data takes one out)
    const pickerNames = picker.locator('.picker__name');
    await expect(picker.getByText('20 of 99 exercises')).toBeVisible();
    await page.screenshot({ path: `reports/picker-${testInfo.project.name}.png` });
    for (const shown of [40, 60, 80, 99]) {
      await picker.getByRole('button', { name: 'Show more' }).click();
      await expect(picker.getByText(`${shown} of 99 exercises`)).toBeVisible();
    }
    await expect(picker.getByRole('button', { name: 'Show more' })).toHaveCount(0);
    expect(new Set(await pickerNames.allTextContents()).size).toBe(99);
    await picker.getByLabel('Starting pose').selectOption('seated');
    await expect(picker.getByText('Ankle Circles – Standing')).toHaveCount(0);
    await expect(picker.getByText('Ankle Circles – Seated')).toBeVisible();
    await picker.getByLabel('Starting pose').selectOption('');
    if (phone) await picker.getByRole('button', { name: 'Close' }).click();

    const warmUp = page.getByRole('region', { name: 'Warm-up' });
    const names = warmUp.locator('.plan-item__name');
    await expect(names).toHaveText(['Ankle Circles – Seated', 'Ankle Circles – Standing']);
    await expect(warmUp.getByLabel('Reps of Ankle Circles – Seated')).toHaveValue('10');
    await expect(page.getByLabel("Reps of Child's Pose – Static")).toHaveValue('2');

    if (!phone) {
      // "Symmetric" starts where the text of the side pills starts
      const symmetric = await warmUp.getByText('Symmetric').evaluate((el) => {
        const text = document.createRange();
        text.selectNodeContents(el);
        return text.getBoundingClientRect().left;
      });
      const pill = await warmUp.locator('.pill-select__text').first().boundingBox();
      expect(Math.abs(symmetric - (pill?.x ?? 0))).toBeLessThan(1);
    }

    // on a phone smaller text would make iOS zoom in (fields.spec.ts)
    if (phone)
      await expect(warmUp.getByLabel('Reps of Ankle Circles – Seated')).toHaveCSS(
        'font-size',
        '16px',
      );

    // reps of an item, saved when the coach presses Enter
    await warmUp.getByLabel('Reps of Ankle Circles – Seated').fill('12');
    await warmUp.getByLabel('Reps of Ankle Circles – Seated').press('Enter');
    await expect(page.getByText('All changes saved')).toBeVisible();

    // alternating sides: the reps cover both sides, so only an even number is saved
    const standing = warmUp.getByLabel('Reps of Ankle Circles – Standing');
    await expect(warmUp.getByLabel('Side of Ankle Circles – Standing')).toHaveValue('both');
    await standing.fill('7');
    await expect(page.getByText('Even numbers only.')).toBeVisible();
    // the message does not push the side out of the row
    const itemBox = await warmUp.locator('.plan-item').nth(1).boundingBox();
    const sideBox = await warmUp.locator('.plan-item__side-select').first().boundingBox();
    expect(sideBox!.x + sideBox!.width).toBeLessThanOrEqual(itemBox!.x + itemBox!.width);
    await page.screenshot({ path: `reports/alternating-${testInfo.project.name}.png` });
    await standing.fill('10');

    // reorder with the keyboard: the second item moves up
    await warmUp
      .getByRole('button', {
        name: 'Move Ankle Circles – Standing',
        exact: true,
      })
      .focus();
    // each step waits for the screen reader announcement of dnd-kit
    const announcement = page.locator('[id^="DndLiveRegion"]');
    await page.keyboard.press('Space');
    await expect(announcement).toHaveText(
      /Ankle Circles – Standing is over position 2 of the warm-up/,
    );
    await page.keyboard.press('ArrowUp');
    await expect(announcement).toHaveText(
      /Ankle Circles – Standing is over position 1 of the warm-up/,
    );
    await page.keyboard.press('Space');
    await expect(announcement).toHaveText(/was dropped at position 1 of the warm-up/);
    await expect(names).toHaveText(['Ankle Circles – Standing', 'Ankle Circles – Seated']);

    // the live plan check names the missing main part (no BR codes)
    if (phone)
      await page
        .getByRole('button', { name: /warnings?/ })
        .first()
        .click();
    await expect(page.getByRole('heading', { name: /A phase is missing/ })).toBeVisible();
    await expect(page.getByText(/BR\d/)).toHaveCount(0);
    if (phone)
      await page
        .getByRole('dialog', { name: 'Plan check' })
        .getByRole('button', { name: 'Close' })
        .click();

    // everything is saved: the order and the reps are there after a reload
    await page.reload();
    await expect(names).toHaveText(['Ankle Circles – Standing', 'Ankle Circles – Seated']);
    await expect(warmUp.getByLabel('Reps of Ankle Circles – Seated')).toHaveValue('12');

    // drag to another phase: the exercise lands between the rows where it is dropped
    const usual = page.viewportSize()!;
    await page.setViewportSize({ width: usual.width, height: 1800 });
    await page.evaluate(() => window.scrollTo(0, 0));
    const coolDown = page.getByRole('region', { name: 'Cool-down' });
    const handle = page.getByRole('button', { name: "Move Child's Pose – Static", exact: true });
    const from = (await handle.boundingBox())!;
    const second = (await warmUp.locator('.plan-item').nth(1).boundingBox())!;
    await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
    await page.mouse.down();
    await page.mouse.move(from.x + from.width / 2, second.y + 10, { steps: 10 });
    await expect(warmUp.locator('.plan-item--drop-before')).toHaveCount(1);
    // the card with the name follows the pointer
    const card = (await page.locator('.plan-drag-card').boundingBox())!;
    expect(Math.abs(card.y - second.y)).toBeLessThan(120);
    await page.screenshot({ path: `reports/drag-${testInfo.project.name}.png` });
    await page.mouse.up();
    await expect(names).toHaveText([
      'Ankle Circles – Standing',
      "Child's Pose – Static",
      'Ankle Circles – Seated',
    ]);
    // the plan check says where the exercise stands (dnd-kit ignores clicks for
    // 50 ms after a drop, so the test waits for the new check first)
    if (phone) await page.getByRole('button', { name: /2 warnings/ }).click();
    await expect(page.getByText('Warm-up, exercise 2').first()).toBeVisible();
    // the rows come to rest without overlapping
    await expect(async () => {
      const upper = (await warmUp.locator('.plan-item').nth(1).boundingBox())!;
      const lower = (await warmUp.locator('.plan-item').nth(2).boundingBox())!;
      expect(lower.y).toBeGreaterThanOrEqual(upper.y + upper.height);
    }).toPass();
    await page.screenshot({ path: `reports/warning-place-${testInfo.project.name}.png` });
    if (phone)
      await page
        .getByRole('dialog', { name: 'Plan check' })
        .getByRole('button', { name: 'Close' })
        .click();
    // and back into the empty cool-down
    const back = (await handle.boundingBox())!;
    const empty = (await coolDown.boundingBox())!;
    await page.mouse.move(back.x + back.width / 2, back.y + back.height / 2);
    await page.mouse.down();
    await page.mouse.move(back.x + back.width / 2, empty.y + empty.height / 2, { steps: 10 });
    await page.mouse.up();
    await expect(coolDown.locator('.plan-item__name')).toHaveText(["Child's Pose – Static"]);
    await expect(page.getByText('All changes saved')).toBeVisible();
    await page.setViewportSize(usual);

    // Finish needs a target; with warnings the coach confirms them
    await page.getByLabel('Target').selectOption({ label: '10 min' });
    await expect(page.getByText('All changes saved')).toBeVisible();
    // the header and the time card fit 1440 px and 360 px
    const before = page.viewportSize()!;
    await page.setViewportSize({ width: phone ? 360 : 1440, height: before.height });
    await page.evaluate(() => window.scrollTo(0, 0));
    await expect(page.getByText('under the target')).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
      ),
    ).toBe(true);
    await page.screenshot({ path: `reports/plan-header-${testInfo.project.name}.png` });
    // the pencil stays in the line of the name, the side does not touch the time
    const heading = await page.getByRole('heading', { level: 1 }).boundingBox();
    const pencil = await page.getByRole('button', { name: 'Rename the plan' }).boundingBox();
    expect(pencil!.y).toBeLessThan(heading!.y + heading!.height);
    const side = await warmUp.locator('.plan-item__side-select').first().boundingBox();
    const timeLeft = await warmUp
      .locator('.plan-item__time')
      .first()
      .evaluate((el) => {
        const text = document.createRange();
        text.selectNodeContents(el.lastChild!);
        return text.getBoundingClientRect().left;
      });
    expect(timeLeft - (side!.x + side!.width)).toBeGreaterThanOrEqual(4);
    await page.setViewportSize(before);
    await page.getByRole('button', { name: 'Finish plan' }).click();
    const confirm = page.getByRole('dialog', {
      name: /^Finish with \d+ warnings?\?$/,
    });
    await expect(confirm.getByText('A phase is missing')).toBeVisible();
    await page.screenshot({ path: `reports/finish-warnings-${testInfo.project.name}.png` });
    await confirm.getByRole('button', { name: 'Finish anyway' }).click();

    // back in the list, the plan is Ready
    await expect(page).toHaveURL(/\/plans$/);
    await expect(page.getByText(`“${title}” is ready`)).toBeVisible();
    await page.getByLabel('Search plans by name').fill(title);
    const row = page.locator('.plan-table tbody tr');
    await expect(row).toHaveCount(1);
    await expect(row.getByText('Ready')).toBeVisible();
  });

  test('a static exercise of one side is added as a left/right pair', async ({
    page,
  }, testInfo) => {
    await page.goto('/plans/new');
    await addExercise(
      page,
      testInfo.project.name === 'phone',
      'main part',
      'Pigeon Stretch – Static',
    );
    const main = page.getByRole('region', { name: 'Main part' });
    const sides = main.getByLabel('Side of Pigeon Stretch – Static');
    const reps = main.getByLabel('Reps of Pigeon Stretch – Static');
    await expect(sides).toHaveCount(2);
    await expect(sides.first()).toHaveValue('left');
    await expect(sides.last()).toHaveValue('right');
    await expect(reps.first()).toHaveValue('2');
    await expect(reps.last()).toHaveValue('2');
    // alternating sides can still be chosen
    await expect(sides.first().locator('option[value=both]')).toHaveText('Alternating');
  });

  test('a locked plan opens read only and can be duplicated to edit', async ({ page }) => {
    await page.goto('/plans');
    await page
      .getByRole('group', { name: 'Status' })
      .getByRole('button', { name: 'Locked' })
      .click();
    await page.getByRole('link', { name: 'Hips and hamstrings', exact: true }).click();

    await expect(
      page.getByRole('heading', { level: 1, name: 'Hips and hamstrings' }),
    ).toBeVisible();
    await expect(page.getByText(/used in \d+ class(es)?, so it can’t be changed/)).toBeVisible();
    await expect(
      page
        .getByRole('region', { name: 'Main part' })
        .getByText(/reps? × \d+ s · /)
        .first(),
    ).toBeVisible();
    await expect(page.getByRole('button', { name: 'Finish plan' })).toHaveCount(0);
    await expect(page.getByRole('textbox')).toHaveCount(0);

    // the copy is a new draft in the builder
    await page.getByRole('button', { name: 'Duplicate to edit' }).click();
    await expect(page.getByText(/^Copy created: Hips and hamstrings \(copy\)$/)).toBeVisible();
    await expect(
      page.getByRole('heading', {
        level: 1,
        name: 'Hips and hamstrings (copy)',
      }),
    ).toBeVisible();
    await expect(page.getByText('Status: Draft')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Finish plan' })).toBeVisible();
  });
});
