// Integration: the participant's check-in page + API client, fetch stubbed.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CheckinForm } from '../types/api';
import { jsonResponse, mockFetch } from '../test/utils';
import { CheckinPage } from './CheckinPage';

const TOKEN = 'test_session_04_xxxxxxxxxxxxxxxxxxxxxxxxxxx';
const URL_RE = new RegExp(`/api/v1/checkin/${TOKEN}$`);

const form: CheckinForm = {
  status: 'open',
  coach_name: 'Laura',
  starts_at: '2026-12-22T17:00:00Z',
  body_areas: [
    { id: 1, code: 'head_neck', name_en: 'Head and neck', name_ru: 'Голова и шея' },
    { id: 6, code: 'lower_back', name_en: 'Lower back', name_ru: 'Поясница' },
    { id: 9, code: 'knee', name_en: 'Knee', name_ru: 'Колено' },
  ],
};

function open(token = TOKEN) {
  return render(
    <MemoryRouter initialEntries={[`/c/${token}`]}>
      <Routes>
        <Route path="/c/:token" element={<CheckinPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

function setBrowserLanguage(...languages: string[]) {
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue(languages);
}

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  document.documentElement.lang = 'en';
});

describe('CheckinPage', () => {
  it('sends an anonymous answer and thanks the participant', async () => {
    setBrowserLanguage('en-GB');
    const fetchMock = mockFetch([
      [new RegExp(`POST .*${URL_RE.source}`), () => new Response(null, { status: 204 })],
      [URL_RE, () => jsonResponse(form)],
    ]);
    open();

    expect(await screen.findByRole('heading', { name: 'How are you today?' })).toBeInTheDocument();
    // coach and time, never the group
    expect(screen.getByText('Laura · Tue, 22 Dec · 19:00')).toBeInTheDocument();
    expect(screen.getByText(/This is not medical advice/)).toBeInTheDocument();
    expect(screen.getByText(/Anonymous and voluntary/)).toBeInTheDocument();

    const submit = screen.getByRole('button', { name: 'Submit' });
    expect(submit).toBeDisabled();
    expect(submit).toHaveAccessibleDescription(/Choose your energy/);

    await userEvent.click(screen.getByRole('radio', { name: 'Low' }));
    expect(submit).toBeDisabled(); // discomfort or "No discomfort" still missing
    await userEvent.click(screen.getByRole('checkbox', { name: 'Knee' }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'Lower back' }));
    await userEvent.click(screen.getByRole('switch', { name: 'Poor sleep last night' }));
    expect(submit).toBeEnabled();
    await userEvent.click(submit);

    expect(await screen.findByRole('heading', { name: 'Thank you!' })).toBeInTheDocument();
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST');
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({
      energy: 'low',
      poor_sleep: true,
      discomfort: [9, 6],
      language: 'en',
    });
    // only a flag in this browser
    expect(window.localStorage.getItem(`kinetune.checkin.${TOKEN}`)).toBe('sent');
  });

  it('"No discomfort" clears the body parts and the other way round', async () => {
    setBrowserLanguage('en');
    const fetchMock = mockFetch([
      [new RegExp(`POST .*${URL_RE.source}`), () => new Response(null, { status: 204 })],
      [URL_RE, () => jsonResponse(form)],
    ]);
    open();
    const knee = await screen.findByRole('checkbox', { name: 'Knee' });
    const none = screen.getByRole('checkbox', { name: 'No discomfort' });
    await userEvent.click(knee);
    await userEvent.click(none);
    expect(knee).not.toBeChecked();
    expect(none).toBeChecked();
    await userEvent.click(knee);
    expect(none).not.toBeChecked();
    await userEvent.click(none);
    await userEvent.click(screen.getByRole('radio', { name: 'High' }));
    await userEvent.click(screen.getByRole('button', { name: 'Submit' }));
    await screen.findByRole('heading', { name: 'Thank you!' });
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST');
    expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({
      energy: 'high',
      poor_sleep: false,
      discomfort: [],
    });
  });

  it('opens in Russian for a Russian browser and keeps the answers when the language changes', async () => {
    setBrowserLanguage('ru-RU', 'en');
    mockFetch([[URL_RE, () => jsonResponse(form)]]);
    open();

    expect(await screen.findByRole('heading', { name: 'Как вы сегодня?' })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe('ru');
    await userEvent.click(screen.getByRole('radio', { name: 'Нормальная' }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'Колено' }));

    const languages = screen.getByRole('group', { name: 'Язык' });
    await userEvent.click(within(languages).getByRole('button', { name: 'EN English' }));
    expect(screen.getByRole('heading', { name: 'How are you today?' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'Normal' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'Knee' })).toBeChecked();
    expect(screen.getByRole('button', { name: 'EN English' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(document.documentElement.lang).toBe('en');
    expect(window.localStorage.getItem('kinetune.language')).toBe('en');
  });

  it('the language chosen before wins over the browser language', async () => {
    setBrowserLanguage('en-US');
    window.localStorage.setItem('kinetune.language', 'ru');
    mockFetch([[URL_RE, () => jsonResponse(form)]]);
    open();
    expect(await screen.findByRole('heading', { name: 'Как вы сегодня?' })).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'Нигде' })).toBeInTheDocument();
  });

  it('shows "already checked in" instead of the form after an answer from this browser', async () => {
    setBrowserLanguage('en');
    window.localStorage.setItem(`kinetune.checkin.${TOKEN}`, 'sent');
    mockFetch([[URL_RE, () => jsonResponse(form)]]);
    open();
    expect(
      await screen.findByRole('heading', { name: /^You have already checked\sin$/ }),
    ).toBeInTheDocument();
    expect(screen.getByText('Laura · Tue, 22 Dec · 19:00')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Submit' })).not.toBeInTheDocument();
  });

  it('shows a closed check-in', async () => {
    setBrowserLanguage('ru');
    mockFetch([[URL_RE, () => jsonResponse({ ...form, status: 'closed' })]]);
    open();
    expect(await screen.findByRole('heading', { name: 'Чек-ин закрыт' })).toBeInTheDocument();
    expect(screen.queryByRole('radio')).not.toBeInTheDocument();
  });

  it('shows "closed" when the coach closes the check-in while the form is open', async () => {
    setBrowserLanguage('en');
    mockFetch([
      [
        new RegExp(`POST .*${URL_RE.source}`),
        () =>
          jsonResponse(
            {
              error: {
                code: 'checkin_full',
                message: 'This check-in has received the maximum number of answers',
              },
            },
            409,
          ),
      ],
      [URL_RE, () => jsonResponse(form)],
    ]);
    open();
    await userEvent.click(await screen.findByRole('radio', { name: 'Low' }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'No discomfort' }));
    await userEvent.click(screen.getByRole('button', { name: 'Submit' }));
    expect(
      await screen.findByRole('heading', { name: 'The check-in is closed' }),
    ).toBeInTheDocument();
    expect(window.localStorage.getItem(`kinetune.checkin.${TOKEN}`)).toBeNull();
  });

  it('keeps the answers when sending fails, so the participant can send again', async () => {
    setBrowserLanguage('en');
    let fail = true;
    mockFetch([
      [
        new RegExp(`POST .*${URL_RE.source}`),
        () => {
          if (fail) throw new TypeError('offline');
          return new Response(null, { status: 204 });
        },
      ],
      [URL_RE, () => jsonResponse(form)],
    ]);
    open();
    await userEvent.click(await screen.findByRole('radio', { name: 'Low' }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'Knee' }));
    await userEvent.click(screen.getByRole('button', { name: 'Submit' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Your answer was not sent');
    expect(screen.getByRole('radio', { name: 'Low' })).toBeChecked();
    fail = false;
    await userEvent.click(screen.getByRole('button', { name: 'Submit' }));
    expect(await screen.findByRole('heading', { name: 'Thank you!' })).toBeInTheDocument();
  });

  it('says the link does not work: unknown token, and a malformed one without a request', async () => {
    setBrowserLanguage('en');
    const fetchMock = mockFetch([
      [URL_RE, () => jsonResponse({ error: { code: 'not_found', message: 'x' } }, 404)],
    ]);
    const { unmount } = open();
    expect(
      await screen.findByRole('heading', { name: /^This link does not\swork$/ }),
    ).toBeInTheDocument();
    unmount();
    open('short');
    expect(
      await screen.findByRole('heading', { name: /^This link does not\swork$/ }),
    ).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('offers to try again when the form cannot be loaded', async () => {
    setBrowserLanguage('en');
    let down = true;
    mockFetch([
      [
        URL_RE,
        () =>
          down
            ? jsonResponse({ error: { code: 'service_unavailable', message: 'x' } }, 503)
            : jsonResponse(form),
      ],
    ]);
    open();
    expect(
      await screen.findByRole('heading', { name: /^The\sform could not be\sloaded$/ }),
    ).toBeInTheDocument();
    down = false;
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('heading', { name: 'How are you today?' })).toBeInTheDocument();
  });
});
