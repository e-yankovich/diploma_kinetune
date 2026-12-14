// Exercise library service: one function per API endpoint.
import type {
  BodyArea,
  ExerciseDetail,
  ExerciseFilters,
  ExerciseSummary,
  Family,
  Page,
} from '../types/api';
import { apiGet } from './client';

/** Largest page the API returns (limit, max 100). */
export const MAX_PAGE_SIZE = 100;

export function listExercises(
  filters: ExerciseFilters,
  page: { limit: number; offset: number } = { limit: MAX_PAGE_SIZE, offset: 0 },
): Promise<Page<ExerciseSummary>> {
  return apiGet<Page<ExerciseSummary>>('/exercises', {
    q: filters.q.trim(),
    mode: filters.mode,
    difficulty: filters.difficulty,
    family_id: filters.familyId,
    sort: filters.sort,
    limit: page.limit,
    offset: page.offset,
  });
}

export function getExercise(id: number): Promise<ExerciseDetail> {
  return apiGet<ExerciseDetail>(`/exercises/${id}`);
}

export function listFamilies(): Promise<Family[]> {
  return apiGet<Family[]>('/families');
}

export function listBodyAreas(): Promise<BodyArea[]> {
  return apiGet<BodyArea[]>('/body-areas');
}
