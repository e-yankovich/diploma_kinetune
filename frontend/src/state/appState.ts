// Global state (React Context + useReducer): the library filters and the plans
// list filters, kept when the coach opens an exercise or a plan and comes back,
// and the notification (toast) queue.
// A state library (Redux, Zustand) is not needed for three small slices; see
// docs/frontend/architecture.md.
import { createContext, useContext } from 'react';
import type { ExerciseFilters, PlanFilters } from '../types/api';

export type ToastKind = 'error' | 'info';

export interface Toast {
  id: number;
  kind: ToastKind;
  message: string;
}

export interface AppState {
  filters: ExerciseFilters;
  planFilters: PlanFilters;
  toasts: Toast[];
}

export const DEFAULT_FILTERS: ExerciseFilters = {
  q: '',
  mode: '',
  difficulty: '',
  familyId: '',
  bodyAreaId: '',
  startingPose: '',
  sort: 'name',
};

/** True when any filter or the search is set (the sort is not a filter). */
export function hasActiveFilters(filters: ExerciseFilters): boolean {
  return Boolean(
    filters.q ||
      filters.mode ||
      filters.difficulty ||
      filters.familyId ||
      filters.bodyAreaId ||
      filters.startingPose,
  );
}

/** Plans list: all statuses, recently used first (decided 10 Dec 2026). */
export const DEFAULT_PLAN_FILTERS: PlanFilters = { q: '', status: '', sort: 'recently_used' };

export const INITIAL_STATE: AppState = {
  filters: DEFAULT_FILTERS,
  planFilters: DEFAULT_PLAN_FILTERS,
  toasts: [],
};

export type AppAction =
  | { type: 'setFilters'; filters: ExerciseFilters }
  | { type: 'resetFilters' }
  | { type: 'setPlanFilters'; filters: PlanFilters }
  | { type: 'addToast'; toast: Toast }
  | { type: 'removeToast'; id: number };

export function appReducer(state: AppState, action: AppAction): AppState {
  switch (action.type) {
    case 'setFilters':
      return { ...state, filters: action.filters };
    case 'resetFilters':
      return { ...state, filters: DEFAULT_FILTERS };
    case 'setPlanFilters':
      return { ...state, planFilters: action.filters };
    case 'addToast':
      return { ...state, toasts: [...state.toasts, action.toast] };
    case 'removeToast':
      return { ...state, toasts: state.toasts.filter((t) => t.id !== action.id) };
  }
}

export interface AppContextValue {
  state: AppState;
  setFilters: (filters: ExerciseFilters) => void;
  resetFilters: () => void;
  setPlanFilters: (filters: PlanFilters) => void;
  notify: (message: string, kind?: ToastKind) => void;
  dismiss: (id: number) => void;
}

export const AppContext = createContext<AppContextValue | null>(null);

export function useAppState(): AppContextValue {
  const context = useContext(AppContext);
  if (!context) throw new Error('useAppState must be used inside AppStateProvider');
  return context;
}
