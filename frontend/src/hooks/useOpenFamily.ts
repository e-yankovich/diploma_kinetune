// Opens the exercise list filtered by one family (from the Families tab and
// from the family chips of an exercise). The other filters are cleared, so the
// list shows exactly the members of the family.
import { useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { DEFAULT_FILTERS, useAppState } from '../state/appState';

export function useOpenFamily(): (familyId: number) => void {
  const { setFilters } = useAppState();
  const navigate = useNavigate();
  return useCallback(
    (familyId: number) => {
      setFilters({ ...DEFAULT_FILTERS, familyId });
      navigate('/library/exercises');
    },
    [setFilters, navigate],
  );
}
