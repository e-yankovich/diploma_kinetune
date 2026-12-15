// Plans service: one function per API endpoint (docs/api/reference/plans.md).
import type { Page, PlanFilters, PlanSummary } from '../types/api';
import { PAGE_SIZE } from './exercises';
import { apiGet, apiPost } from './client';

export function listPlans(
  filters: PlanFilters,
  page: { limit: number; offset: number } = { limit: PAGE_SIZE, offset: 0 },
): Promise<Page<PlanSummary>> {
  return apiGet<Page<PlanSummary>>('/plans', {
    q: filters.q.trim(),
    display_status: filters.status,
    sort: filters.sort,
    limit: page.limit,
    offset: page.offset,
  });
}

/** Copies a plan (also a locked one): the copy is a new draft "<title> (copy)". */
export function copyPlan(id: number): Promise<{ id: number; title: string }> {
  return apiPost<{ id: number; title: string }>(`/plans/${id}/copies`);
}
