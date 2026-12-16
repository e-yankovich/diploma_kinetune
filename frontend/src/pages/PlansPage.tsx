// /plans — the coach's plans (Figma "3 · Plans list"): search, status filter
// All / Draft / Ready / Locked, sort (Recently used by default), count, "Show
// more" (20 plans at a time). The filters live in the global state, so they
// are kept when the coach opens a plan and comes back.
// Row actions: Draft -> "Continue" (opens the plan), Ready and Locked ->
// "Schedule" (the session form with the plan chosen), "…" -> Duplicate.
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError } from '../api/client';
import { copyPlan } from '../api/plans';
import { Button } from '../components/Button';
import { buttonClass } from '../components/buttonClass';
import { PageHeader } from '../components/PageHeader';
import { PillSelect } from '../components/PillSelect';
import { PlanTable } from '../components/PlanTable';
import { SearchBox } from '../components/SearchBox';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { usePlans } from '../hooks/usePlans';
import { DEFAULT_PLAN_FILTERS, useAppState } from '../state/appState';
import {
  PLAN_SORTS,
  PLAN_STATUSES,
  type PlanDisplayStatus,
  type PlanSort,
  type PlanSummary,
} from '../types/api';
import { humanize, plural } from '../utils/format';

const STATUS_TABS: { value: PlanDisplayStatus | ''; label: string }[] = [
  { value: '', label: 'All' },
  ...PLAN_STATUSES.map((s) => ({ value: s, label: humanize(s) })),
];

const SORT_LABEL: Record<PlanSort, string> = {
  recently_used: 'Recently used',
  last_edited: 'Last edited',
  title: 'Name',
  duration: 'Duration',
};
const SORT_OPTIONS = PLAN_SORTS.map((s) => ({ value: s, label: SORT_LABEL[s] }));

export function PlansPage() {
  const { state, setPlanFilters, notify } = useAppState();
  const filters = state.planFilters;
  const plans = usePlans(filters);
  const [copyingId, setCopyingId] = useState<number | null>(null);
  // a new key clears the search box together with the filters
  const [resetCount, setResetCount] = useState(0);

  const filtered = Boolean(filters.q || filters.status);
  const left = plans.total === null ? 0 : plans.total - plans.items.length;

  function reset() {
    setPlanFilters({ ...DEFAULT_PLAN_FILTERS, sort: filters.sort });
    setResetCount((n) => n + 1);
  }

  async function duplicate(plan: PlanSummary) {
    setCopyingId(plan.id);
    try {
      const copy = await copyPlan(plan.id);
      notify(`Copy created: ${copy.title}`, 'info');
      plans.reload();
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.userMessage : 'The plan could not be copied.');
    } finally {
      setCopyingId(null);
    }
  }

  return (
    <>
      <PageHeader
        title="Plans"
        count={plans.total === null ? undefined : plural(plans.total, 'plan')}
      >
        <Link to="/plans/new" className={buttonClass({ variant: 'dark' })}>
          <span aria-hidden="true">+</span> New plan
        </Link>
      </PageHeader>

      <div className="plans-toolbar" role="search" aria-label="Filter plans">
        <SearchBox
          key={resetCount}
          id="plans-q"
          label="Search plans by name"
          value={filters.q}
          onSearch={(q) => setPlanFilters({ ...filters, q })}
        />
        <div className="segmented segmented--compact" role="group" aria-label="Status">
          {STATUS_TABS.map((tab) => {
            const active = filters.status === tab.value;
            return (
              <button
                key={tab.label}
                type="button"
                aria-pressed={active}
                className={active ? 'segmented__item segmented__item--active' : 'segmented__item'}
                onClick={() => setPlanFilters({ ...filters, status: tab.value })}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
        <PillSelect
          kind="choice"
          label="Sort"
          value={filters.sort}
          options={SORT_OPTIONS}
          onChange={(v) => setPlanFilters({ ...filters, sort: v as PlanSort })}
        />
      </div>

      {filtered && (
        <div className="list-meta">
          <p className="muted" aria-live="polite">
            {!plans.loading && plans.total !== null && `${plural(plans.total, 'plan')} found`}
          </p>
          <button type="button" className="link-button" onClick={reset}>
            Reset filters
          </button>
        </div>
      )}

      {plans.loading && <SkeletonRows />}
      {!plans.loading && plans.error && (
        <StateMessage
          kind="error"
          title="The plans could not be loaded"
          message={plans.error.userMessage}
          onRetry={plans.reload}
        />
      )}
      {!plans.loading && !plans.error && plans.items.length === 0 && filtered && (
        <StateMessage title="No plans match" message="Change the search or the status filter." />
      )}
      {!plans.loading && !plans.error && plans.items.length === 0 && !filtered && (
        <StateMessage
          title="No plans yet"
          message="Build your first class plan from the exercise library with “New plan”."
        />
      )}
      {!plans.loading && plans.items.length > 0 && (
        <>
          <PlanTable plans={plans.items} copyingId={copyingId} onDuplicate={duplicate} />
          {plans.hasMore && (
            <div className="show-more">
              <Button variant="secondary" disabled={plans.loadingMore} onClick={plans.loadMore}>
                {plans.loadingMore ? 'Loading…' : `Show more · ${left} left`}
              </Button>
            </div>
          )}
        </>
      )}
    </>
  );
}
