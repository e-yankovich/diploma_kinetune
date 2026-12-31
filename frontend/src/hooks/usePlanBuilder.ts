// State of the plan builder and its autosave (one request per action, decided
// 15 Dec 2026). Writes run one after another, each with the version the coach
// saw (If-Match), and every write answers with the whole plan. After each write
// the plan check runs again (live warnings). A new plan (/plans/new) is created
// in the database by the coach's first action, so opening "New plan" and
// leaving creates nothing (decided 15 Dec 2026).
//
// Errors: 412 (changed meanwhile) and 409 (locked, rule refused) reload the
// plan and show the API message; other errors show a toast and reload too, so
// the screen always shows what is saved.
import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/client';
import {
  addItem,
  checkPlan,
  createPlan,
  deleteItem,
  finishPlan,
  getPlan,
  updateItem,
  updatePlan,
} from '../api/plans';
import { useAppState } from '../state/appState';
import type {
  ExerciseSummary,
  Phase,
  PlanDetail,
  PlanFinishResult,
  PlanItemCreate,
  PlanItemUpdate,
  PlanUpdate,
  PlanWarning,
} from '../types/api';
import { moveLocally, newItemDefaults, UNTITLED } from '../utils/planBuilder';

export type SaveState = 'idle' | 'saving' | 'saved' | 'failed';

export interface PlanBuilder {
  plan: PlanDetail | null;
  /** loading an existing plan */
  loading: boolean;
  loadError: ApiError | null;
  /** null until the first check arrives (or for a new, empty plan) */
  warnings: PlanWarning[] | null;
  saveState: SaveState;
  rename: (title: string) => void;
  setTarget: (minutes: number | null) => void;
  add: (exercise: ExerciseSummary, phase: Phase) => void;
  change: (itemId: number, change: PlanItemUpdate) => void;
  move: (itemId: number, phase: Phase, position: number) => void;
  remove: (itemId: number) => void;
  /** null when the request failed (the error was shown) */
  finish: (confirmWarnings: boolean) => Promise<PlanFinishResult | null>;
  reload: () => void;
}

function toApiError(cause: unknown): ApiError {
  return cause instanceof ApiError ? cause : new ApiError(500, 'internal_error', String(cause));
}

/**
 * @param planId  existing plan, or null for /plans/new
 * @param onCreated  called once with the new plan's id (the page replaces the URL)
 */
export function usePlanBuilder(
  planId: number | null,
  onCreated: (id: number) => void,
): PlanBuilder {
  const { notify } = useAppState();
  const [plan, setPlanState] = useState<PlanDetail | null>(null);
  const [loading, setLoading] = useState(planId !== null);
  const [loadError, setLoadError] = useState<ApiError | null>(null);
  const [warnings, setWarnings] = useState<PlanWarning[] | null>(null);
  const [saveState, setSaveState] = useState<SaveState>('idle');
  const planRef = useRef<PlanDetail | null>(null);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const onCreatedRef = useRef(onCreated);
  onCreatedRef.current = onCreated;

  const setPlan = useCallback((next: PlanDetail | null) => {
    planRef.current = next;
    setPlanState(next);
  }, []);

  /** Runs the check for the plan as it is now; an answer for an older version is dropped. */
  const refreshCheck = useCallback(async (id: number) => {
    try {
      const check = await checkPlan(id);
      if (planRef.current?.id === id && planRef.current.version === check.version) {
        setWarnings(check.warnings);
      }
    } catch {
      // the panel keeps the last result; the next change checks again
    }
  }, []);

  const load = useCallback(
    async (id: number) => {
      const loaded = await getPlan(id);
      setPlan(loaded);
      // a locked plan is shown read only: no plan check
      if (!loaded.is_locked) void refreshCheck(id);
      return loaded;
    },
    [setPlan, refreshCheck],
  );

  useEffect(() => {
    // the plan created by the first action is already shown: nothing to load
    if (planId === null || planRef.current?.id === planId) return;
    let cancelled = false;
    setLoading(true);
    setLoadError(null);
    getPlan(planId)
      .then((loaded) => {
        if (cancelled) return;
        setPlan(loaded);
        if (!loaded.is_locked) void refreshCheck(planId);
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        const error = toApiError(cause);
        setLoadError(error);
        if (error.status !== 404) notify(error.userMessage);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [planId, setPlan, refreshCheck, notify]);

  /**
   * Queues one write. `send` gets the saved plan (created first for a new
   * plan) and returns the answer of the API; `optimistic` is shown at once.
   */
  const run = useCallback(
    (
      send: (current: PlanDetail) => Promise<PlanDetail>,
      options: { optimistic?: (current: PlanDetail) => PlanDetail; firstTitle?: string } = {},
    ): Promise<void> => {
      const task = queue.current.then(async () => {
        setSaveState('saving');
        let current = planRef.current;
        try {
          if (current === null) {
            current = await createPlan({ title: options.firstTitle || UNTITLED });
            setPlan(current);
            onCreatedRef.current(current.id);
          }
          if (options.optimistic) setPlan(options.optimistic(current));
          const saved = await send(current);
          setPlan(saved);
          setSaveState('saved');
          void refreshCheck(saved.id);
        } catch (cause) {
          const error = toApiError(cause);
          setSaveState('failed');
          notify(error.userMessage);
          if (current !== null) {
            try {
              await load(current.id);
              setSaveState('saved');
            } catch {
              // keep the failed state; the coach can reload the page
            }
          }
        }
      });
      queue.current = task;
      return task;
    },
    [setPlan, refreshCheck, notify, load],
  );

  const writeFields = useCallback(
    (fields: PlanUpdate, firstTitle?: string) =>
      run((current) => updatePlan(current.id, fields, current.version), { firstTitle }),
    [run],
  );

  const rename = useCallback(
    (title: string) => {
      if (planRef.current === null) {
        // a new plan: creating it with this title is the whole action
        void run(async (current) => current, { firstTitle: title });
      } else if (title !== planRef.current.title) {
        void writeFields({ title });
      }
    },
    [run, writeFields],
  );

  const setTarget = useCallback(
    (minutes: number | null) => {
      if (planRef.current?.target_duration_min === minutes) return;
      void writeFields({ target_duration_min: minutes });
    },
    [writeFields],
  );

  const add = useCallback(
    (exercise: ExerciseSummary, phase: Phase) => {
      const item: PlanItemCreate = {
        exercise_id: exercise.id,
        phase,
        ...newItemDefaults(exercise),
      };
      void run((current) => addItem(current.id, item, current.version));
    },
    [run],
  );

  const change = useCallback(
    (itemId: number, itemChange: PlanItemUpdate) => {
      void run((current) => updateItem(current.id, itemId, itemChange, current.version));
    },
    [run],
  );

  const move = useCallback(
    (itemId: number, phase: Phase, position: number) => {
      void run((current) => updateItem(current.id, itemId, { phase, position }, current.version), {
        optimistic: (current) => moveLocally(current, itemId, phase, position),
      });
    },
    [run],
  );

  const remove = useCallback(
    (itemId: number) => {
      void run((current) => deleteItem(current.id, itemId, current.version), {
        optimistic: (current) => ({
          ...current,
          items: current.items.filter((item) => item.id !== itemId),
        }),
      });
    },
    [run],
  );

  const finish = useCallback(
    async (confirmWarnings: boolean): Promise<PlanFinishResult | null> => {
      let result: PlanFinishResult | null = null;
      await run(async (current) => {
        result = await finishPlan(current.id, confirmWarnings, current.version);
        setWarnings(result.warnings);
        return result.plan;
      });
      return result;
    },
    [run],
  );

  const reload = useCallback(() => {
    if (planId === null) return;
    setLoading(true);
    setLoadError(null);
    load(planId)
      .catch((cause: unknown) => setLoadError(toApiError(cause)))
      .finally(() => setLoading(false));
  }, [planId, load]);

  return {
    plan,
    loading,
    loadError,
    warnings,
    saveState,
    rename,
    setTarget,
    add,
    change,
    move,
    remove,
    finish,
    reload,
  };
}
