import { act, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DEFAULT_FILTERS } from '../state/appState';
import { bodyAreas, families } from '../test/fixtures';
import type { ExerciseFilters } from '../types/api';
import { ExerciseFilterBar } from './ExerciseFilterBar';

function setup(value: ExerciseFilters = DEFAULT_FILTERS) {
  const onChange = vi.fn();
  render(
    <ExerciseFilterBar
      value={value}
      families={families}
      bodyAreas={bodyAreas}
      onChange={onChange}
    />,
  );
  return { onChange };
}

describe('ExerciseFilterBar', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('applies a filter at once, without an Apply button', async () => {
    const { onChange } = setup();
    expect(screen.queryByRole('button', { name: 'Apply' })).not.toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Mode'), 'static');
    expect(onChange).toHaveBeenCalledWith({ ...DEFAULT_FILTERS, mode: 'static' });
    await userEvent.selectOptions(screen.getByLabelText('Starting pose'), 'kneeling');
    expect(onChange).toHaveBeenLastCalledWith({ ...DEFAULT_FILTERS, startingPose: 'kneeling' });
  });

  it('offers only body parts with joints and sends the id as a number', async () => {
    const { onChange } = setup();
    expect(screen.queryByRole('option', { name: 'Abdomen' })).not.toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Body part'), 'Knee');
    expect(onChange).toHaveBeenCalledWith({ ...DEFAULT_FILTERS, bodyAreaId: 9 });
  });

  it('lists the families with their size and marks a chosen filter', () => {
    setup({ ...DEFAULT_FILTERS, familyId: 2 });
    expect(screen.getByRole('option', { name: 'hip mobility (1)' })).toBeInTheDocument();
    expect(screen.getByLabelText('Family').parentElement).toHaveClass('pill-select--active');
    expect(screen.getByLabelText('Mode').parentElement).not.toHaveClass('pill-select--active');
  });

  it('applies the search after a pause in typing', () => {
    vi.useFakeTimers();
    const { onChange } = setup();
    fireEvent.change(screen.getByLabelText('Search by name'), { target: { value: 'ank' } });
    fireEvent.change(screen.getByLabelText('Search by name'), { target: { value: 'ankle ' } });
    act(() => vi.advanceTimersByTime(299));
    expect(onChange).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(1));
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith({ ...DEFAULT_FILTERS, q: 'ankle' });
  });

  it('shows an error and does not search for one character', () => {
    vi.useFakeTimers();
    const { onChange } = setup();
    const input = screen.getByLabelText('Search by name');
    fireEvent.change(input, { target: { value: 'a' } });
    expect(screen.queryByText('Enter at least 2 characters.')).not.toBeInTheDocument();
    act(() => vi.advanceTimersByTime(300));
    expect(screen.getByText('Enter at least 2 characters.')).toBeInTheDocument();
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(onChange).not.toHaveBeenCalled();
  });
});
