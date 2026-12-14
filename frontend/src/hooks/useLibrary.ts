// Data hooks of the exercise library pages.
import { useCallback } from 'react';
import {
  getExercise,
  listBodyAreas,
  listExercises,
  listFamilies,
  PAGE_SIZE,
} from '../api/exercises';
import type {
  BodyArea,
  ExerciseDetail,
  ExerciseFilters,
  ExerciseSummary,
  Family,
} from '../types/api';
import { useAsync, type AsyncState } from './useAsync';
import { usePagedList, type PagedList } from './usePagedList';

/** The exercise list, 20 at a time; the first page again whenever the filters change. */
export function useExercises(filters: ExerciseFilters): PagedList<ExerciseSummary> {
  // the filters object changes only through setFilters (global state)
  const load = useCallback(
    (offset: number) => listExercises(filters, { limit: PAGE_SIZE, offset }),
    [filters],
  );
  return usePagedList(load, JSON.stringify(filters));
}

export function useExercise(id: number): AsyncState<ExerciseDetail> {
  return useAsync(() => getExercise(id), [id]);
}

export function useFamilies(): AsyncState<Family[]> {
  return useAsync(listFamilies, []);
}

export function useBodyAreas(): AsyncState<BodyArea[]> {
  return useAsync(listBodyAreas, []);
}
