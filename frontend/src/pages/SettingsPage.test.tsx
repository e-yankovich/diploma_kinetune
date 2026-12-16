// Settings: the coach's name (saved with PATCH /auth/me), the read-only
// e-mail, Change password (client checks, API field errors, success) and Log out.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { Layout } from '../components/Layout';
import { RequireAuth } from '../components/RequireAuth';
import { AppStateProvider } from '../state/AppStateProvider';
import { AuthProvider } from '../state/AuthProvider';
import { coachAccount } from '../test/fixtures';
import { jsonResponse, mockFetch } from '../test/utils';
import { SettingsPage } from './SettingsPage';

type FetchRoute = [RegExp, (init?: RequestInit) => Response];

function renderSettings(routes: FetchRoute[] = []) {
  const fetchMock = mockFetch([
    [/GET \/api\/v1\/auth\/me$/, () => jsonResponse(coachAccount)],
    ...routes,
  ]);
  render(
    <AppStateProvider>
      <MemoryRouter initialEntries={['/settings']}>
        <Routes>
          <Route element={<AuthProvider />}>
            <Route path="/login" element={<h1>Login page</h1>} />
            <Route element={<RequireAuth />}>
              <Route element={<Layout inner />}>
                <Route path="/settings" element={<SettingsPage />} />
              </Route>
            </Route>
          </Route>
        </Routes>
      </MemoryRouter>
    </AppStateProvider>,
  );
  return fetchMock;
}

/** RequireAuth shows the page after GET /auth/me. */
async function ready() {
  await screen.findByDisplayValue('Laura');
}

function bodyOf(fetchMock: ReturnType<typeof mockFetch>, pattern: RegExp) {
  const call = fetchMock.mock.calls.find(([url, init]) =>
    pattern.test(`${init?.method ?? 'GET'} ${String(url)}`),
  );
  return call ? JSON.parse(String(call[1]?.body)) : undefined;
}

describe('SettingsPage', () => {
  it('shows the name and the read-only e-mail, without a language switch', async () => {
    renderSettings();
    await ready();
    expect(screen.getByLabelText('Email')).toHaveValue('laura@kinetune.test');
    expect(screen.getByLabelText('Email')).toHaveAttribute('readonly');
    expect(screen.getByText('Your login. Only the admin can change it.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    expect(screen.queryByText('Language')).not.toBeInTheDocument();
  });

  it('saves a changed name, cleaned like the backend does', async () => {
    const fetchMock = renderSettings([
      [
        /PATCH \/api\/v1\/auth\/me$/,
        () => jsonResponse({ ...coachAccount, display_name: 'Laura K' }),
      ],
    ]);
    await ready();
    const name = screen.getByLabelText('Name');
    await userEvent.clear(name);
    await userEvent.type(name, '  Laura   K ');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('Name saved')).toBeInTheDocument();
    expect(bodyOf(fetchMock, /PATCH/)).toEqual({ display_name: 'Laura K' });
    expect(name).toHaveValue('Laura K');
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  it('refuses an empty name without a request', async () => {
    const fetchMock = renderSettings();
    await ready();
    await userEvent.clear(screen.getByLabelText('Name'));
    await userEvent.type(screen.getByLabelText('Name'), '   ');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Enter your name.');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('checks the new password in the browser before sending it', async () => {
    const fetchMock = renderSettings();
    await ready();
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }));
    const dialog = screen.getByRole('dialog', { name: 'Change password' });
    const submit = within(dialog).getByRole('button', { name: 'Change password' });
    expect(within(dialog).getByText('At least 10 characters.')).toBeInTheDocument();
    await userEvent.click(submit);
    expect(within(dialog).getByText('Enter your current password.')).toBeInTheDocument();
    expect(within(dialog).getByText('Use at least 10 characters.')).toBeInTheDocument();
    // the hint gives way to the error (the same rule is not shown twice)
    expect(within(dialog).queryByText('At least 10 characters.')).not.toBeInTheDocument();

    await userEvent.type(within(dialog).getByLabelText('Current password'), 'Old-password-1');
    await userEvent.type(within(dialog).getByLabelText('New password'), 'New-password-1');
    await userEvent.type(within(dialog).getByLabelText('Repeat new password'), 'New-password-2');
    await userEvent.click(submit);
    expect(within(dialog).getByText('The passwords do not match.')).toBeInTheDocument();

    await userEvent.clear(within(dialog).getByLabelText('New password'));
    await userEvent.type(within(dialog).getByLabelText('New password'), 'Old-password-1');
    await userEvent.click(submit);
    expect(
      within(dialog).getByText('The new password must differ from the current one.'),
    ).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('shows a wrong current password from the API at its field', async () => {
    renderSettings([
      [
        /PUT \/api\/v1\/auth\/me\/password$/,
        () =>
          jsonResponse(
            {
              error: {
                code: 'validation_error',
                message: 'The request is not valid',
                details: [{ location: 'body.current_password', message: 'Wrong current password' }],
              },
            },
            422,
          ),
      ],
    ]);
    await ready();
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }));
    const dialog = screen.getByRole('dialog', { name: 'Change password' });
    await userEvent.type(within(dialog).getByLabelText('Current password'), 'not-my-password');
    await userEvent.type(within(dialog).getByLabelText('New password'), 'New-password-1');
    await userEvent.type(within(dialog).getByLabelText('Repeat new password'), 'New-password-1');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Change password' }));
    expect(await within(dialog).findByText('Wrong current password')).toBeInTheDocument();
    expect(within(dialog).getByLabelText('Current password')).toHaveAttribute(
      'aria-invalid',
      'true',
    );
  });

  it('changes the password, closes the dialog and stays logged in', async () => {
    const fetchMock = renderSettings([
      [/PUT \/api\/v1\/auth\/me\/password$/, () => new Response(null, { status: 204 })],
    ]);
    await ready();
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }));
    const dialog = screen.getByRole('dialog', { name: 'Change password' });
    await userEvent.type(within(dialog).getByLabelText('Current password'), 'Old-password-1');
    await userEvent.type(within(dialog).getByLabelText('New password'), 'New-password-1');
    await userEvent.type(within(dialog).getByLabelText('Repeat new password'), 'New-password-1');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Change password' }));
    expect(
      await screen.findByText('Password changed. Other devices are logged out.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(bodyOf(fetchMock, /PUT/)).toEqual({
      current_password: 'Old-password-1',
      new_password: 'New-password-1',
    });
    expect(screen.getByRole('heading', { name: 'Settings', level: 1 })).toBeInTheDocument();
  });

  it('logs out and opens the login page', async () => {
    const fetchMock = renderSettings([
      [/POST \/api\/v1\/auth\/logout$/, () => new Response(null, { status: 204 })],
    ]);
    await ready();
    await userEvent.click(screen.getByRole('button', { name: 'Log out' }));
    expect(await screen.findByRole('heading', { name: 'Login page' })).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/auth/logout'))).toBe(true);
  });
});
