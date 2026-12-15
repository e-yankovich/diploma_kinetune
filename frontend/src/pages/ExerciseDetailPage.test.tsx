import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { detail, families } from '../test/fixtures';
import { jsonResponse, mockFetch, renderAt } from '../test/utils';
import type { ExerciseDetail } from '../types/api';
import { ExerciseDetailPage } from './ExerciseDetailPage';

const PATH = '/library/exercises/:id';

function show(exercise: ExerciseDetail) {
  mockFetch([
    [/\/exercises\/\d+$/, () => jsonResponse(exercise)],
    [/\/families/, () => jsonResponse(families)],
  ]);
  renderAt(`/library/exercises/${exercise.id}`, PATH, <ExerciseDetailPage />);
}

describe('ExerciseDetailPage', () => {
  it('shows the main facts, muscles and the joint load in words', async () => {
    show(detail);
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Ankle Circles – Standing' }),
    ).toBeInTheDocument();
    const facts = screen.getByRole('list', { name: 'Main facts' });
    for (const text of ['Dynamic', 'Easy', 'Balance', 'Asymmetric · per side', '2 s / rep']) {
      expect(within(facts).getByText(text)).toBeInTheDocument();
    }
    expect(screen.getByText(/Rotation of foot/)).toBeInTheDocument();
    expect(screen.getByText('Calves')).toHaveClass('chip--accent');
    expect(screen.getByText('Tibialis anterior')).toHaveClass('chip--neutral');
    expect(screen.getByText('Ankle')).toBeInTheDocument();
    expect(screen.getByText('Medium')).toBeInTheDocument();
    expect(screen.getByText('secondary')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Back to the library' })).toHaveAttribute(
      'href',
      '/library/exercises',
    );
  });

  it('links the easier version and says when no compensation is needed', async () => {
    show(detail);
    const easier = await screen.findByRole('list', { name: 'Easier versions' });
    expect(within(easier).getByRole('link', { name: /Ankle Circles – Seated/ })).toHaveAttribute(
      'href',
      '/library/exercises/2',
    );
    expect(screen.queryByRole('list', { name: 'Harder versions' })).not.toBeInTheDocument();
    // the easier variation is listed once (under Easier), the same-level one under Same level
    const same = screen.getByRole('list', { name: 'Same-level versions' });
    expect(within(same).getAllByRole('link')).toHaveLength(1);
    expect(
      within(same).getByRole('link', { name: 'Ankle Flexion and Extension – Standing' }),
    ).toHaveAttribute('href', '/library/exercises/4');
    expect(screen.getByText('No compensating exercise needed after this one.')).toBeInTheDocument();
  });

  it('opens the list of a family from its chip', async () => {
    show(detail);
    await userEvent.click(
      await screen.findByRole('button', { name: 'Exercises of the family ankle mobility' }),
    );
    expect(screen.getByText('other page')).toBeInTheDocument();
  });

  it('handles an exercise without description, graph links or muscles', async () => {
    show({
      ...detail,
      description: null,
      is_symmetric: true,
      is_active: false,
      muscles: [],
      variations: [],
      regressions: [],
      progressions: [],
      compensations: [{ id: 9, name: 'Child’s Pose – Static', difficulty: 1 }],
    });
    expect(await screen.findByText('Symmetric')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Description' })).not.toBeInTheDocument();
    expect(screen.getByText('No muscles (relaxation exercise).')).toBeInTheDocument();
    expect(screen.getByText('No other version in the library.')).toBeInTheDocument();
    expect(screen.getByText(/This exercise is inactive/)).toBeInTheDocument();
    const comp = screen.getByRole('list', { name: 'Compensating exercises' });
    expect(within(comp).getByRole('link', { name: /Child’s Pose/ })).toBeInTheDocument();
  });

  it('shows "not found" for an unknown exercise (404)', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    mockFetch([
      [
        /\/exercises\/9999$/,
        () => jsonResponse({ error: { code: 'not_found', message: 'x' } }, 404),
      ],
    ]);
    renderAt('/library/exercises/9999', PATH, <ExerciseDetailPage />);
    expect(await screen.findByText('Exercise not found')).toBeInTheDocument();
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('does not call the API for an invalid id', async () => {
    const fetchMock = mockFetch([]);
    vi.spyOn(console, 'error').mockImplementation(() => {});
    renderAt('/library/exercises/abc', PATH, <ExerciseDetailPage />);
    expect(await screen.findByText('Exercise not found')).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith('/api/v1/exercises/abc', expect.anything());
  });
});
