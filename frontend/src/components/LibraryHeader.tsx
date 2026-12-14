// Title of the Library section with the Exercises / Families tabs (tabs are links).
import { NavLink } from 'react-router-dom';
import { PageHeader } from './PageHeader';

const TABS = [
  { to: '/library/exercises', label: 'Exercises' },
  { to: '/library/families', label: 'Families' },
];

export function LibraryHeader() {
  return (
    <PageHeader title="Library">
      <nav aria-label="Library" className="segmented">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end
            className={({ isActive }) =>
              isActive ? 'segmented__item segmented__item--active' : 'segmented__item'
            }
          >
            {tab.label}
          </NavLink>
        ))}
      </nav>
    </PageHeader>
  );
}
