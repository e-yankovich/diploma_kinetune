// "Choose a plan" (Figma "6 · New session · choose plan step"): the second step
// of the session form, in the same dialog (a tall sheet on phones). Only plans
// a session can use are listed: ready and locked ones. "Recently used" shows
// the last three used plans; below them all plans, 20 at a time.
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { PAGE_SIZE } from '../api/exercises';
import { listSchedulablePlans } from '../api/sessions';
import { usePagedList } from '../hooks/usePagedList';
import type { PlanSummary } from '../types/api';
import { formatDay, formatMinutes, plural } from '../utils/format';
import { Button } from './Button';
import { PillSelect } from './PillSelect';
import { SearchBox } from './SearchBox';
import { buttonClass } from './buttonClass';

type PickerSort = 'title' | 'duration';
const SORT_OPTIONS = [
  { value: 'title', label: 'A–Z' },
  { value: 'duration', label: 'Duration' },
];
const RECENT_COUNT = 3;

function planFacts(plan: PlanSummary): string {
  const used = plan.last_used_at ? `used ${formatDay(plan.last_used_at)}` : 'never used';
  return `${formatMinutes(plan.duration_sec)} · ${plural(plan.item_count, 'exercise')} · ${used}`;
}

function PlanOption({
  plan,
  selected,
  onPick,
}: {
  plan: PlanSummary;
  selected: boolean;
  onPick: (plan: PlanSummary) => void;
}) {
  return (
    <li>
      <button
        type="button"
        className={selected ? 'plan-option plan-option--selected' : 'plan-option'}
        aria-pressed={selected}
        onClick={() => onPick(plan)}
      >
        <span className="plan-option__title">{plan.title}</span>
        <span className="plan-option__facts">{planFacts(plan)}</span>
        {selected && (
          <span className="plan-option__check" aria-hidden="true">
            ✓
          </span>
        )}
      </button>
    </li>
  );
}

interface Props {
  selectedId: number | null;
  onPick: (plan: PlanSummary) => void;
}

export function PlanPicker({ selectedId, onPick }: Props) {
  const [q, setQ] = useState('');
  const [sort, setSort] = useState<PickerSort>('title');
  const [recent, setRecent] = useState<PlanSummary[]>([]);

  useEffect(() => {
    let alive = true;
    listSchedulablePlans('', 'recently_used', { limit: RECENT_COUNT, offset: 0 })
      .then((page) => {
        if (alive) setRecent(page.items.filter((p) => p.last_used_at !== null));
      })
      .catch(() => {
        // the full list below still works; its own error is shown there
      });
    return () => {
      alive = false;
    };
  }, []);

  const load = useCallback(
    (offset: number) => listSchedulablePlans(q, sort, { limit: PAGE_SIZE, offset }),
    [q, sort],
  );
  const plans = usePagedList(load, `${q}#${sort}`);
  const left = plans.total === null ? 0 : plans.total - plans.items.length;

  return (
    <div className="plan-picker">
      <SearchBox id="plan-picker-q" label="Search plans by name" value={q} onSearch={setQ} />
      <div className="plan-picker__tools">
        <PillSelect
          kind="choice"
          label="Sort"
          value={sort}
          options={SORT_OPTIONS}
          onChange={(v) => setSort(v as PickerSort)}
        />
        <Link to="/plans/new" className={buttonClass({ variant: 'secondary' })}>
          <span aria-hidden="true">+</span> New plan
        </Link>
      </div>
      <p className="hint">Drafts are not listed: finish a plan to schedule it.</p>

      {!q && recent.length > 0 && (
        <section aria-labelledby="picker-recent">
          <h3 id="picker-recent" className="overline">
            Recently used
          </h3>
          <ul className="plan-options">
            {recent.map((plan) => (
              <PlanOption
                key={plan.id}
                plan={plan}
                selected={plan.id === selectedId}
                onPick={onPick}
              />
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="picker-all">
        <h3 id="picker-all" className="overline" aria-live="polite">
          {q ? 'Found' : 'All plans'}
          {plans.total !== null && ` · ${plans.total}`}
        </h3>
        {plans.loading && <p className="muted">Loading…</p>}
        {!plans.loading && plans.error && (
          <p className="field__error" role="alert">
            {plans.error.userMessage}
          </p>
        )}
        {!plans.loading && !plans.error && plans.items.length === 0 && (
          <p className="muted">
            {q ? 'No ready plan matches.' : 'No ready plans yet. Build a plan and finish it first.'}
          </p>
        )}
        <ul className="plan-options">
          {plans.items.map((plan) => (
            <PlanOption
              key={plan.id}
              plan={plan}
              selected={plan.id === selectedId}
              onPick={onPick}
            />
          ))}
        </ul>
        {plans.hasMore && (
          <div className="show-more">
            <Button variant="secondary" disabled={plans.loadingMore} onClick={plans.loadMore}>
              {plans.loadingMore ? 'Loading…' : `Show more · ${left} left`}
            </Button>
          </div>
        )}
      </section>
    </div>
  );
}
