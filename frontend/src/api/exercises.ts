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

/** Items per page: the API default; the UI loads the next page with "Show more". */
export const PAGE_SIZE = 20;

export function listExercises(
  filters: ExerciseFilters,
  page: { limit: number; offset: number } = { limit: PAGE_SIZE, offset: 0 },
): Promise<Page<ExerciseSummary>> {
  return apiGet<Page<ExerciseSummary>>('/exercises', {
    q: filters.q.trim(),
    mode: filters.mode,
    difficulty: filters.difficulty,
    family_id: filters.familyId,
    body_area_id: filters.bodyAreaId,
    starting_pose: filters.startingPose,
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
