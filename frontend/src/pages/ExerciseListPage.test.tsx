// Integration: page + hooks + API client + global state, with fetch stubbed.
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { bodyAreas, exercises, families, pageOf } from '../test/fixtures';
import { jsonResponse, mockFetch, renderAt } from '../test/utils';
import type { ExerciseSummary } from '../types/api';
import { ExerciseListPage } from './ExerciseListPage';

const PATH = '/library/exercises';

/** 25 exercises: the API returns them 20 at a time, by offset. */
const many: ExerciseSummary[] = Array.from({ length: 25 }, (_, i) => ({
  ...exercises[0],
  id: 100 + i,
  name: `Exercise ${String(i + 1).padStart(2, '0')}`,
}));

function libraryApi(list: () => Response) {
  return mockFetch([
    [/\/families/, () => jsonResponse(families)],
    [/\/body-areas/, () => jsonResponse(bodyAreas)],
    [/\/exercises/, list],
  ]);
}

describe('ExerciseListPage', () => {
  it('loads the first page and sorts by difficulty on request', async () => {
    const fetchMock = libraryApi(() => jsonResponse(pageOf(exercises)));
    renderAt(PATH, PATH, <ExerciseListPage />);

    expect(screen.getByLabelText('Loading')).toBeInTheDocument();
    expect(await screen.findByText('2 exercises')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ankle Circles – Seated' })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/exercises?sort=name&limit=20&offset=0',
      expect.anything(),
    );
    // all exercises are shown: no "Show more", no "Reset filters"
    expect(screen.queryByRole('button', { name: /Show more/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Reset filters' })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /Difficulty/ }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/v1/exercises?sort=difficulty&limit=20&offset=0',
        expect.anything(),
      ),
    );
  });

  it('sorts with the pill of the phone layout and marks the same column', async () => {
    const fetchMock = libraryApi(() => jsonResponse(pageOf(exercises)));
    renderAt(PATH, PATH, <ExerciseListPage />);
    await screen.findByText('2 exercises');
    await userEvent.selectOptions(screen.getByLabelText('Sort'), 'Difficulty');
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/v1/exercises?sort=difficulty&limit=20&offset=0',
        expect.anything(),
      ),
    );
    expect(await screen.findByRole('columnheader', { name: /Difficulty/ })).toHaveAttribute(
      'aria-sort',
      'ascending',
    );
  });

  it('shows more exercises on request and appends them', async () => {
    const fetchMock = libraryApi(() => {
      const calls = fetchMock.mock.calls;
      const url = String(calls[calls.length - 1][0]);
      const offset = Number(new URL(url, 'http://x').searchParams.get('offset'));
      return jsonResponse(pageOf(many.slice(offset, offset + 20), many.length, 20, offset));
    });
    renderAt(PATH, PATH, <ExerciseListPage />);

    expect(await screen.findByText('25 exercises')).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(21); // header + 20
    await userEvent.click(screen.getByRole('button', { name: 'Show more · 5 left' }));
    expect(await screen.findByRole('link', { name: 'Exercise 25' })).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(26);
    expect(screen.getByRole('link', { name: 'Exercise 01' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Show more/ })).not.toBeInTheDocument();
  });

  it('keeps the shown exercises when the next page fails', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    let calls = 0;
    libraryApi(() =>
      ++calls === 1
        ? jsonResponse(pageOf(many.slice(0, 20), many.length))
        : jsonResponse({ error: { code: 'internal_error', message: 'boom' } }, 500),
    );
    renderAt(PATH, PATH, <ExerciseListPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Show more · 5 left' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Something went wrong');
    expect(screen.getAllByRole('row')).toHaveLength(21);
    expect(screen.getByRole('button', { name: 'Show more · 5 left' })).toBeEnabled();
  });

  it('reloads from the first page when a filter changes, and resets', async () => {
    const fetchMock = libraryApi(() => jsonResponse(pageOf(exercises)));
    renderAt(PATH, PATH, <ExerciseListPage />);
    await screen.findByText('2 exercises');

    await userEvent.selectOptions(await screen.findByLabelText('Body part'), 'Knee');
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/v1/exercises?body_area_id=9&sort=name&limit=20&offset=0',
        expect.anything(),
      ),
    );
    await userEvent.click(await screen.findByRole('button', { name: 'Reset filters' }));
    expect(screen.getByLabelText('Body part')).toHaveValue('');
    expect(screen.queryByRole('button', { name: 'Reset filters' })).not.toBeInTheDocument();
  });

  it('shows an error state and a toast when the server fails', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    libraryApi(() =>
      jsonResponse({ error: { code: 'service_unavailable', message: 'down' } }, 503),
    );
    renderAt(PATH, PATH, <ExerciseListPage />);

    expect(await screen.findByText('The exercises could not be loaded')).toBeInTheDocument();
    const message = 'The service is temporarily unavailable. Please try again in a moment.';
    expect(screen.getByRole('status')).toHaveTextContent(message);
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
  });

  it('shows an empty state when nothing matches', async () => {
    libraryApi(() => jsonResponse(pageOf([])));
    renderAt(PATH, PATH, <ExerciseListPage />);
    expect(await screen.findByText('No exercises match the filters')).toBeInTheDocument();
    expect(screen.getByText('0 exercises')).toBeInTheDocument();
  });
});
