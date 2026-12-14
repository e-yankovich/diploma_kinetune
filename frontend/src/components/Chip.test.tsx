import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { DifficultyChip, LevelChip, LoadChip, ModeChip } from './Chip';

describe('chips', () => {
  it('show the label and the colour of the value', () => {
    render(
      <>
        <ModeChip value="stato_dynamic" />
        <DifficultyChip value={3} />
        <LoadChip value="low" />
        <LevelChip value="same_level" />
      </>,
    );
    expect(screen.getByText('Stato-dynamic')).toHaveClass('chip', 'chip--stato_dynamic');
    expect(screen.getByText('Hard')).toHaveClass('chip--hard');
    expect(screen.getByText('Low')).toHaveClass('chip--easy');
    expect(screen.getByText('Same level')).toHaveClass('chip--neutral');
  });

  it('falls back to a neutral chip for an unknown difficulty', () => {
    render(<DifficultyChip value={7} />);
    expect(screen.getByText('7')).toHaveClass('chip--neutral');
  });
});
