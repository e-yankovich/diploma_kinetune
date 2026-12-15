import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Chip, DifficultyChip, ModeChip } from './Chip';

describe('chips', () => {
  it('show the label and the colour of the value', () => {
    render(
      <>
        <ModeChip value="stato_dynamic" />
        <DifficultyChip value={3} />
        <Chip tone="plain">Seated</Chip>
      </>,
    );
    expect(screen.getByText('Stato-dynamic')).toHaveClass('chip', 'chip--stato_dynamic');
    expect(screen.getByText('Hard')).toHaveClass('chip--hard');
    expect(screen.getByText('Seated')).toHaveClass('chip--plain');
  });

  it('falls back to a neutral chip for an unknown difficulty', () => {
    render(<DifficultyChip value={7} />);
    expect(screen.getByText('7')).toHaveClass('chip--neutral');
  });
});
