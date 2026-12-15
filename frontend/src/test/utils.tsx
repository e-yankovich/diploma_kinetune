// Test helpers: render with router + global state; fake fetch responses.
import { render } from '@testing-library/react';
import type { ReactElement } from 'react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { vi } from 'vitest';
import { Layout } from '../components/Layout';
import { AppStateProvider } from '../state/AppStateProvider';

export function renderAt(path: string, routePath: string, element: ReactElement) {
  return render(
    <AppStateProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<Layout />}>
            <Route path={routePath} element={element} />
            <Route path="*" element={<p>other page</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </AppStateProvider>,
  );
}

export function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  });
}

/**
 * Stubs fetch: the first route whose pattern matches "METHOD url" (or the url)
 * answers; unknown requests fail the test. The handler gets the request init.
 */
export function mockFetch(routes: [RegExp, (init?: RequestInit) => Response][]) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const request = `${init?.method ?? 'GET'} ${url}`;
    const match = routes.find(([pattern]) => pattern.test(request));
    if (!match) throw new Error(`Unexpected request: ${request}`);
    return match[1](init);
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}
