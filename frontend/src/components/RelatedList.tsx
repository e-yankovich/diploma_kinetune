// Linked exercises as rows that open the exercise (easier, same level, harder,
// compensating). The group heading says how they relate; no chip per row.
import { Link } from 'react-router-dom';
import type { ExerciseRef } from '../types/api';

export function RelatedList({ items, label }: { items: ExerciseRef[]; label: string }) {
  return (
    <ul className="related-list" aria-label={label}>
      {items.map((item) => (
        <li key={item.id}>
          <Link to={`/library/exercises/${item.id}`} className="related-list__link">
            <span className="related-list__name">{item.name}</span>
            <span className="related-list__chevron" aria-hidden="true">
              ›
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
