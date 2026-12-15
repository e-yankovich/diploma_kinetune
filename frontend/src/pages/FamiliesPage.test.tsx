import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { families } from '../test/fixtures';
import { jsonResponse, mockFetch, renderAt } from '../test/utils';
import { FamiliesPage } from './FamiliesPage';

const PATH = '/library/families';

describe('FamiliesPage', () => {
  it('shows each family with its size, first exercises and the rest', async () => {
    mockFetch([[/\/families/, () => jsonResponse(families)]]);
    renderAt(PATH, PATH, <FamiliesPage />);
    expect(await screen.findByText('2 families')).toBeInTheDocument();
    expect(screen.getByText('13 exercises')).toBeInTheDocument();
    expect(screen.getByText('Ankle Circles – Standing')).toBeInTheDocument();
    expect(screen.getByText('+ 10 more')).toBeInTheDocument();
    // a family with one exercise: no "+ 0 more"
    expect(screen.getByText('1 exercise')).toBeInTheDocument();
    expect(screen.queryByText('+ 0 more')).not.toBeInTheDocument();
  });

  it('searches the families by name', async () => {
    mockFetch([[/\/families/, () => jsonResponse(families)]]);
    renderAt(PATH, PATH, <FamiliesPage />);
    await screen.findByText('2 families');
    await userEvent.type(screen.getByLabelText('Search families'), 'HIP');
    expect(screen.getByText('1 family')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'ankle mobility' })).not.toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText('Search families'));
    await userEvent.type(screen.getByLabelText('Search families'), 'yoga');
    expect(screen.getByText('No families match the search')).toBeInTheDocument();
  });

  it('opens the exercise list of a family', async () => {
    mockFetch([[/\/families/, () => jsonResponse(families)]]);
    renderAt(PATH, PATH, <FamiliesPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'ankle mobility' }));
    expect(screen.getByText('other page')).toBeInTheDocument();
  });
});
