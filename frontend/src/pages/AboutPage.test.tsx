import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { AboutPage } from './AboutPage';

describe('AboutPage', () => {
  it('explains the class in four steps and links to the rules and the library', () => {
    render(
      <MemoryRouter>
        <AboutPage />
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { level: 1, name: 'About Kinetune' })).toBeInTheDocument();
    const steps = within(screen.getByRole('list')).getAllByRole('heading', { level: 3 });
    expect(steps.map((h) => h.textContent)).toEqual([
      'Build a plan',
      'Participants check in',
      'Get suggestions',
      'You decide',
    ]);
    expect(screen.getByRole('link', { name: 'How the rules work' })).toHaveAttribute(
      'href',
      '/rules',
    );
    expect(screen.getByRole('link', { name: 'Open the library' })).toHaveAttribute(
      'href',
      '/library/exercises',
    );
    expect(screen.getByRole('region', { name: 'Privacy' })).toHaveTextContent('anonymous');
  });
});
