// Data hooks of the plans pages.
import { useCallback } from 'react';
import { PAGE_SIZE } from '../api/exercises';
import { listPlans } from '../api/plans';
import type { PlanFilters, PlanSummary } from '../types/api';
import { usePagedList, type PagedList } from './usePagedList';

/** The plans list, 20 at a time; the first page again whenever the filters change. */
export function usePlans(filters: PlanFilters): PagedList<PlanSummary> {
  // the filters object changes only through setPlanFilters (global state)
  const load = useCallback(
    (offset: number) => listPlans(filters, { limit: PAGE_SIZE, offset }),
    [filters],
  );
  return usePagedList(load, JSON.stringify(filters));
}
