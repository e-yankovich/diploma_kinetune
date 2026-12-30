import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { AiNotes } from './SuggestionSource';

describe('AiNotes', () => {
  it('shows one note as plain text and several as a list', () => {
    const { rerender } = render(<AiNotes notes={['Suggest a smaller range.']} />);
    expect(screen.getByText('Suggest a smaller range.')).toBeInTheDocument();
    expect(screen.queryByRole('list')).not.toBeInTheDocument();

    rerender(<AiNotes notes={['Suggest a smaller range.', 'Remind people they can rest.']} />);
    expect(screen.getAllByRole('listitem')).toHaveLength(2);
  });

  it('shows nothing without notes', () => {
    const { container } = render(<AiNotes notes={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});
