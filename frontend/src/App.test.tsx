// Routing: the shell with navigation is on every coach route; "/" opens Sessions;
// unknown URLs show the 404 page; without a session every coach route opens the
// login page, which returns to the same address after the login.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { App } from './App';
import { AppStateProvider } from './state/AppStateProvider';
import {
  bodyAreas,
  coachAccount,
  exercises,
  families,
  pageOf,
  planDetail,
  plans,
  sessionDetail,
} from './test/fixtures';
import { jsonResponse, mockFetch } from './test/utils';

type Route = [RegExp, (init?: RequestInit) => Response];

/** A logged-in coach: GET /auth/me answers, then the given routes. */
function loggedIn(routes: Route[] = []) {
  return mockFetch([[/\/auth\/me$/, () => jsonResponse(coachAccount)], ...routes]);
}

function renderApp(path: string) {
  return render(
    <AppStateProvider>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </AppStateProvider>,
  );
}

describe('App routes', () => {
  it('opens Sessions from the start address', async () => {
    loggedIn([[/\/sessions\?/, () => jsonResponse(pageOf([]))]]);
    renderApp('/');
    expect(await screen.findByRole('heading', { name: 'Sessions', level: 1 })).toBeInTheDocument();
    expect(await screen.findByText('No sessions planned')).toBeInTheDocument();
  });

  it('opens a session and its QR code full screen, without the navigation', async () => {
    loggedIn([[/\/sessions\/4$/, () => jsonResponse(sessionDetail())]]);
    renderApp('/sessions/4');
    expect(
      await screen.findByRole('heading', { name: 'Tuesday evening', level: 1 }),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole('link', { name: 'Show QR' }));
    expect(await screen.findByRole('heading', { name: 'Scan to check in' })).toBeInTheDocument();
    expect(screen.queryByRole('navigation', { name: 'Main navigation' })).not.toBeInTheDocument();
  });

  it('opens the plans list, a plan in the builder and New plan', async () => {
    loggedIn([
      [/\/plans\?/, () => jsonResponse(pageOf(plans))],
      [/\/plans\/\d+\/check$/, () => jsonResponse({ plan_id: 6, version: '100', warnings: [] })],
      [/\/plans\/\d+$/, () => jsonResponse(planDetail({ id: 6, title: 'Ankles and calves' }))],
    ]);
    renderApp('/plans');
    expect(await screen.findByRole('heading', { name: 'Plans', level: 1 })).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('link', { name: 'Ankles and calves' }));
    expect(
      await screen.findByRole('heading', { name: 'Ankles and calves', level: 1 }),
    ).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Main part' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Back' }));
    await userEvent.click(await screen.findByRole('link', { name: /New plan/ }));
    expect(await screen.findByRole('heading', { name: 'New plan', level: 1 })).toBeInTheDocument();
    expect(screen.getByLabelText('Plan name')).toHaveFocus();
  });

  it('opens Settings with the gear and About from Settings', async () => {
    loggedIn([[/\/sessions\?/, () => jsonResponse(pageOf([]))]]);
    renderApp('/sessions');
    await userEvent.click(await screen.findByRole('link', { name: 'Settings' }));
    expect(await screen.findByRole('heading', { name: 'Settings', level: 1 })).toBeInTheDocument();
    expect(screen.getByLabelText('Email')).toHaveValue('laura@kinetune.test');
    await userEvent.click(screen.getByRole('link', { name: /About Kinetune/ }));
    expect(
      await screen.findByRole('heading', { name: 'About Kinetune', level: 1 }),
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'How a class works' })).toBeInTheDocument();
    expect(screen.queryByText(/version \d/i)).not.toBeInTheDocument();
  });

  it('opens the rules from the main navigation, without rule codes', async () => {
    loggedIn([[/\/sessions\?/, () => jsonResponse(pageOf([]))]]);
    renderApp('/sessions');
    await screen.findByRole('heading', { name: 'Sessions', level: 1 });
    const [topNav] = screen.getAllByRole('navigation', { name: 'Main navigation' });
    await userEvent.click(within(topNav).getByRole('link', { name: 'Rules' }));
    expect(await screen.findByRole('heading', { name: 'Rules', level: 1 })).toBeInTheDocument();
    const main = screen.getByRole('main');
    // every rule of the plan check has its title and a text
    expect(main.querySelectorAll('[aria-label="Plan check rules"] dt')).toHaveLength(8);
    for (const text of main.querySelectorAll('dd')) expect(text).not.toBeEmptyDOMElement();
    expect(main).not.toHaveTextContent(/BR\d/);
  });

  it('shows the 404 page for an unknown URL', async () => {
    loggedIn();
    renderApp('/no-such-page');
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to the start page' })).toHaveAttribute(
      'href',
      '/sessions',
    );
  });

  it('redirects the old library addresses', async () => {
    loggedIn([
      [/\/families/, () => jsonResponse(families)],
      [/\/body-areas/, () => jsonResponse(bodyAreas)],
      [/\/exercises/, () => jsonResponse(pageOf(exercises))],
    ]);
    renderApp('/exercises');
    expect(await screen.findByText('2 exercises')).toBeInTheDocument();
    const tabs = screen.getByRole('navigation', { name: 'Library' });
    expect(within(tabs).getByRole('link', { name: 'Exercises' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });

  it('opens the families tab of the library', async () => {
    loggedIn([
      [/\/families/, () => jsonResponse(families)],
      [/\/body-areas/, () => jsonResponse(bodyAreas)],
      [/\/exercises/, () => jsonResponse(pageOf(exercises))],
    ]);
    renderApp('/sessions');
    const [topNav] = await screen.findAllByRole('navigation', { name: 'Main navigation' });
    await userEvent.click(within(topNav).getByRole('link', { name: 'Library' }));
    const tabs = screen.getByRole('navigation', { name: 'Library' });
    await userEvent.click(within(tabs).getByRole('link', { name: 'Families' }));
    expect(await screen.findByText(families[0].name)).toBeInTheDocument();
    // the families page renders its own header: look the tabs up again
    const newTabs = screen.getByRole('navigation', { name: 'Library' });
    expect(within(newTabs).getByRole('link', { name: 'Families' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });
});

describe('Login', () => {
  const sessionsList: Route = [/\/sessions\?/, () => jsonResponse(pageOf([]))];

  it('sends a coach without a session to the login page and back to the same screen', async () => {
    let session = false;
    const fetchMock = mockFetch([
      [
        /GET \/api\/v1\/auth\/me$/,
        () =>
          session
            ? jsonResponse(coachAccount)
            : jsonResponse({ error: { code: 'unauthorized', message: 'No' } }, 401),
      ],
      [
        /POST \/api\/v1\/auth\/login$/,
        () => {
          session = true;
          return jsonResponse(coachAccount);
        },
      ],
      [/\/plans\?/, () => jsonResponse(pageOf(plans))],
    ]);
    renderApp('/plans?status=ready');
    expect(await screen.findByRole('heading', { name: 'Log in', level: 1 })).toBeInTheDocument();
    expect(screen.queryByRole('navigation', { name: 'Main navigation' })).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Email'), 'laura@kinetune.test');
    await userEvent.type(screen.getByLabelText('Password'), 'Test-Only-2026!');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(await screen.findByRole('heading', { name: 'Plans', level: 1 })).toBeInTheDocument();
    const login = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/auth/login'));
    expect(JSON.parse(String(login?.[1]?.body))).toEqual({
      email: 'laura@kinetune.test',
      password: 'Test-Only-2026!',
    });
  });

  it('shows one message for a wrong email or password and marks both fields', async () => {
    mockFetch([
      [/\/auth\/me$/, () => jsonResponse({ error: { code: 'unauthorized', message: 'No' } }, 401)],
      [
        /\/auth\/login$/,
        () =>
          jsonResponse(
            { error: { code: 'invalid_credentials', message: 'Wrong email or password' } },
            401,
          ),
      ],
    ]);
    renderApp('/login');
    await userEvent.type(await screen.findByLabelText('Email'), 'nobody@kinetune.test');
    await userEvent.type(screen.getByLabelText('Password'), 'wrong');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Wrong email or password. Check them and try again.',
    );
    expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByLabelText('Password')).toHaveAttribute('aria-invalid', 'true');
  });

  it('shows the lock message after too many failed attempts', async () => {
    mockFetch([
      [/\/auth\/me$/, () => jsonResponse({ error: { code: 'unauthorized', message: 'No' } }, 401)],
      [
        /\/auth\/login$/,
        () =>
          jsonResponse(
            {
              error: {
                code: 'too_many_requests',
                message: 'Too many failed attempts; try again in 15 min',
              },
            },
            429,
            { 'Retry-After': '900' },
          ),
      ],
    ]);
    renderApp('/login');
    await userEvent.type(await screen.findByLabelText('Email'), 'laura@kinetune.test');
    await userEvent.type(screen.getByLabelText('Password'), 'anything');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Too many failed attempts; try again in 15 min',
    );
  });

  it('asks for both fields before sending anything', async () => {
    const fetchMock = mockFetch([
      [/\/auth\/me$/, () => jsonResponse({ error: { code: 'unauthorized', message: 'No' } }, 401)],
    ]);
    renderApp('/login');
    await userEvent.click(await screen.findByRole('button', { name: 'Log in' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Enter your email and password.');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('shows and hides the password', async () => {
    mockFetch([
      [/\/auth\/me$/, () => jsonResponse({ error: { code: 'unauthorized', message: 'No' } }, 401)],
    ]);
    renderApp('/login');
    const password = await screen.findByLabelText('Password');
    expect(password).toHaveAttribute('type', 'password');
    await userEvent.click(screen.getByRole('button', { name: 'Show password' }));
    expect(password).toHaveAttribute('type', 'text');
    await userEvent.click(screen.getByRole('button', { name: 'Hide password' }));
    expect(password).toHaveAttribute('type', 'password');
  });

  it('opens the start page when a logged-in coach opens /login', async () => {
    loggedIn([sessionsList]);
    renderApp('/login');
    expect(await screen.findByRole('heading', { name: 'Sessions', level: 1 })).toBeInTheDocument();
  });

  it('goes to the login page when a request answers 401 later (session ended elsewhere)', async () => {
    let ended = false;
    mockFetch([
      [/\/auth\/me$/, () => jsonResponse(coachAccount)],
      [
        /\/sessions\?/,
        () =>
          ended
            ? jsonResponse({ error: { code: 'unauthorized', message: 'No' } }, 401)
            : jsonResponse(pageOf([])),
      ],
      [/\/plans\?/, () => jsonResponse({ error: { code: 'unauthorized', message: 'No' } }, 401)],
    ]);
    renderApp('/sessions');
    expect(await screen.findByText('No sessions planned')).toBeInTheDocument();
    ended = true;
    const [topNav] = screen.getAllByRole('navigation', { name: 'Main navigation' });
    await userEvent.click(within(topNav).getByRole('link', { name: 'Plans' }));
    expect(await screen.findByRole('heading', { name: 'Log in', level: 1 })).toBeInTheDocument();
  });

  it('keeps the participant check-in outside the coach login', async () => {
    const fetchMock = mockFetch([
      [/\/checkin\/abc$/, () => jsonResponse({ error: { code: 'not_found', message: 'No' } }, 404)],
    ]);
    renderApp('/c/abc');
    await screen.findByRole('heading', { level: 1 });
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/auth/'))).toBe(false);
  });

  it('shows About without a login', async () => {
    mockFetch([
      [/\/auth\/me$/, () => jsonResponse({ error: { code: 'unauthorized', message: 'No' } }, 401)],
    ]);
    renderApp('/login');
    await userEvent.click(await screen.findByRole('link', { name: 'About Kinetune' }));
    expect(
      await screen.findByRole('heading', { name: 'About Kinetune', level: 1 }),
    ).toBeInTheDocument();
  });
});
