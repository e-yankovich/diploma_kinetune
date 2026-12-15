// /library/families — the movement families (Figma "Library / Families"):
// search by name, cards with the size and the first exercises; a card opens
// the exercise list filtered by that family. About 20 families: the list is
// loaded whole and searched in the browser.
import { useState } from 'react';
import { LibraryHeader } from '../components/LibraryHeader';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { useFamilies } from '../hooks/useLibrary';
import { useOpenFamily } from '../hooks/useOpenFamily';
import type { Family } from '../types/api';

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

function FamilyCard({ family, onOpen }: { family: Family; onOpen: () => void }) {
  const more = family.exercise_count - family.first_exercises.length;
  return (
    <li className="family-card">
      <div className="family-card__head">
        <h2 className="family-card__name">
          {/* the button covers the whole card */}
          <button type="button" className="family-card__open" onClick={onOpen}>
            {family.name}
          </button>
        </h2>
        <span className="family-card__count">
          {plural(family.exercise_count, 'exercise')}
          <span aria-hidden="true"> ›</span>
        </span>
      </div>
      {family.first_exercises.length > 0 && (
        <ul className="family-card__names">
          {family.first_exercises.map((name) => (
            <li key={name}>{name}</li>
          ))}
        </ul>
      )}
      {more > 0 && <p className="family-card__more">+ {more} more</p>}
    </li>
  );
}

export function FamiliesPage() {
  const { data, error, loading, reload } = useFamilies();
  const openFamily = useOpenFamily();
  const [query, setQuery] = useState('');

  const text = query.trim().toLowerCase();
  const shown = (data ?? []).filter((f) => f.name.toLowerCase().includes(text));

  return (
    <>
      <LibraryHeader />
      <div className="filter-bar" role="search">
        <div className="search-field">
          <label htmlFor="family-q" className="visually-hidden">
            Search families
          </label>
          <input
            id="family-q"
            type="search"
            placeholder="Search families"
            value={query}
            maxLength={100}
            autoComplete="off"
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>
      {loading && <SkeletonRows rows={6} />}
      {!loading && error && (
        <StateMessage
          kind="error"
          title="The families could not be loaded"
          message={error.userMessage}
          onRetry={reload}
        />
      )}
      {!loading && data && (
        <>
          <p className="muted list-meta" aria-live="polite">
            <span>
              {plural(shown.length, 'family', 'families')}
              <span className="list-meta__hint">
                {' '}
                · a family groups exercises that can stand in for each other
              </span>
            </span>
          </p>
          {shown.length === 0 ? (
            <StateMessage title="No families match the search" message="Change the search text." />
          ) : (
            <ul className="family-grid">
              {shown.map((family) => (
                <FamilyCard key={family.id} family={family} onOpen={() => openFamily(family.id)} />
              ))}
            </ul>
          )}
        </>
      )}
    </>
  );
}
