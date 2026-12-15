// Plans service: one function per API endpoint (docs/api/reference/plans.md).
// The builder saves one action per request (autosave); every write answers with
// the whole plan. Writes send the version the coach saw (If-Match).
import type {
  Page,
  Phase,
  PlanCheck,
  PlanDetail,
  PlanFilters,
  PlanFinishResult,
  PlanSummary,
  Side,
} from '../types/api';
import { apiDelete, apiGet, apiPatch, apiPost } from './client';
import { PAGE_SIZE } from './exercises';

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
export function copyPlan(id: number): Promise<PlanDetail> {
  return apiPost<PlanDetail>(`/plans/${id}/copies`);
}

export function getPlan(id: number): Promise<PlanDetail> {
  return apiGet<PlanDetail>(`/plans/${id}`);
}

export interface PlanFields {
  title?: string;
  notes?: string | null;
  target_duration_min?: number | null;
}

export function createPlan(fields: PlanFields & { title: string }): Promise<PlanDetail> {
  return apiPost<PlanDetail>('/plans', fields);
}

export function updatePlan(id: number, fields: PlanFields, version: string): Promise<PlanDetail> {
  return apiPatch<PlanDetail>(`/plans/${id}`, fields, { ifMatch: version });
}

export interface NewItem {
  exercise_id: number;
  phase: Phase;
  position?: number;
  side?: Side;
  reps_count: number;
}

export function addItem(planId: number, item: NewItem, version: string): Promise<PlanDetail> {
  return apiPost<PlanDetail>(`/plans/${planId}/items`, item, { ifMatch: version });
}

export interface ItemChange {
  phase?: Phase;
  position?: number;
  side?: Side;
  reps_count?: number;
}

export function updateItem(
  planId: number,
  itemId: number,
  change: ItemChange,
  version: string,
): Promise<PlanDetail> {
  return apiPatch<PlanDetail>(`/plans/${planId}/items/${itemId}`, change, { ifMatch: version });
}

export function deleteItem(planId: number, itemId: number, version: string): Promise<PlanDetail> {
  return apiDelete<PlanDetail>(`/plans/${planId}/items/${itemId}`, { ifMatch: version });
}

/** The plan check BR1–BR8 (read only). */
export function checkPlan(id: number): Promise<PlanCheck> {
  return apiGet<PlanCheck>(`/plans/${id}/check`);
}

/** "Finish plan"; confirmWarnings = "Finish anyway". */
export function finishPlan(
  id: number,
  confirmWarnings: boolean,
  version: string,
): Promise<PlanFinishResult> {
  return apiPost<PlanFinishResult>(
    `/plans/${id}/finish`,
    { confirm_warnings: confirmWarnings },
    { ifMatch: version },
  );
}
