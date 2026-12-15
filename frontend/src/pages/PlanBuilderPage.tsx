// /plans/:id and /plans/new — the plan builder (US2.1, US2.2; Figma "4 · Plan
// builder"). Wide screens (>= 75em): library panel | plan | plan check.
// Narrower: the plan alone; "Add" opens the library full screen, the warnings
// pill opens the plan check as a sheet.
// Autosave: one request per action (usePlanBuilder). "Save as draft" only goes
// back to the list (everything is saved already); "Finish plan" runs the final
// check and asks "Finish with N warnings?" when warnings remain.
import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core';
import { sortableKeyboardCoordinates } from '@dnd-kit/sortable';
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ApiError } from '../api/client';
import { copyPlan } from '../api/plans';
import { Button } from '../components/Button';
import { buttonClass } from '../components/buttonClass';
import { Card } from '../components/Card';
import { Dialog } from '../components/Dialog';
import { ExercisePicker } from '../components/ExercisePicker';
import { PlanCheckPanel } from '../components/PlanCheckPanel';
import { PlanDurationCard } from '../components/PlanDurationCard';
import { PlanPhase } from '../components/PlanPhase';
import { PlanStatusChip } from '../components/PlanTable';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { useMediaQuery } from '../hooks/useMediaQuery';
import { usePlanBuilder, type SaveState } from '../hooks/usePlanBuilder';
import { useAppState } from '../state/appState';
import { PHASES, type Phase, type PlanDetail, type PlanWarning } from '../types/api';
import { plural } from '../utils/format';
import { itemsOf, phaseDropId, RULE_TITLE, TITLE_MAX, UNTITLED } from '../utils/planBuilder';

const WIDE = '(min-width: 75em)';
const HIGHLIGHT_MS = 5000;

/** One line per rule in the "Finish with N warnings?" list: [rule, number of warnings]. */
function countByRule(warnings: PlanWarning[]): [number, number][] {
  const counts = new Map<number, number>();
  warnings.forEach((w) => counts.set(w.rule_id, (counts.get(w.rule_id) ?? 0) + 1));
  return [...counts.entries()];
}

const SAVE_TEXT: Record<SaveState, string> = {
  idle: 'All changes saved',
  saving: 'Saving…',
  saved: 'All changes saved',
  failed: 'Not saved',
};

function PlanTitle({ plan, onRename }: { plan: PlanDetail | null; onRename: (t: string) => void }) {
  const [editing, setEditing] = useState(plan === null);
  const [text, setText] = useState(plan?.title ?? '');
  const tooLong = text.trim().length > TITLE_MAX;

  function commit() {
    const title = text.trim();
    if (tooLong) return;
    if (title) onRename(title);
    else setText(plan?.title ?? '');
    // a new plan stays in the edit mode until it has a title
    setEditing(!title && plan === null);
  }

  if (!editing) {
    return (
      <div className="builder__title-row">
        <h1 className="builder__title">{plan?.title ?? UNTITLED}</h1>
        <button
          type="button"
          className="icon-button builder__rename"
          aria-label="Rename the plan"
          onClick={() => {
            setText(plan?.title ?? '');
            setEditing(true);
          }}
        >
          <span aria-hidden="true">✎</span>
        </button>
      </div>
    );
  }
  return (
    <div className="builder__title-row">
      <h1 className="visually-hidden">{plan?.title ?? 'New plan'}</h1>
      <label htmlFor="plan-title" className="visually-hidden">
        Plan name
      </label>
      <input
        id="plan-title"
        className="builder__title-input"
        placeholder={UNTITLED}
        value={text}
        // the field appears on the coach's own click (or opens a new plan)
        autoFocus
        aria-invalid={tooLong ? true : undefined}
        aria-describedby={tooLong ? 'plan-title-error' : undefined}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') commit();
          if (e.key === 'Escape') {
            setText(plan?.title ?? '');
            setEditing(plan === null);
          }
        }}
      />
      {tooLong && (
        <span id="plan-title-error" className="field__error">
          Use at most {TITLE_MAX} characters.
        </span>
      )}
    </div>
  );
}

function LockedPlan({ plan }: { plan: PlanDetail }) {
  const navigate = useNavigate();
  const { notify } = useAppState();
  const [busy, setBusy] = useState(false);
  async function duplicate() {
    setBusy(true);
    try {
      const copy = await copyPlan(plan.id);
      notify(`Copy created: ${copy.title}`, 'info');
      navigate(`/plans/${copy.id}`);
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.userMessage : 'The plan could not be copied.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="builder__title-row">
        <h1 className="builder__title">{plan.title}</h1>
        <PlanStatusChip plan={plan} />
      </div>
      <Card>
        <p>
          This plan was used in {plural(plan.used_count, 'class', 'classes')}, so it can’t be
          changed. Duplicate it to make a new version.
        </p>
        <Button variant="dark" disabled={busy} onClick={duplicate}>
          Duplicate to edit
        </Button>
      </Card>
    </>
  );
}

export function PlanBuilderPage() {
  const { id } = useParams();
  const planId = id === 'new' ? null : Number(id);
  if (planId !== null && !(Number.isInteger(planId) && planId > 0)) {
    return (
      <StateMessage title="Plan not found" message="Check the address or open the plans list." />
    );
  }
  return <Builder planId={planId} />;
}

function Builder({ planId }: { planId: number | null }) {
  const navigate = useNavigate();
  const { notify } = useAppState();
  const wide = useMediaQuery(WIDE);
  const builder = usePlanBuilder(planId, (newId) => navigate(`/plans/${newId}`, { replace: true }));
  const { plan, warnings } = builder;
  const [pickerPhase, setPickerPhase] = useState<Phase>('main');
  const [pickerOpen, setPickerOpen] = useState(false);
  const [checkOpen, setCheckOpen] = useState(false);
  const [finishWarnings, setFinishWarnings] = useState<PlanWarning[] | null>(null);
  const [finishing, setFinishing] = useState(false);
  const [targetError, setTargetError] = useState<string | null>(null);
  const [highlighted, setHighlighted] = useState<Set<number>>(new Set());
  const targetRef = useRef<HTMLDivElement>(null);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  useEffect(() => {
    if (highlighted.size === 0) return;
    const timer = window.setTimeout(() => setHighlighted(new Set()), HIGHLIGHT_MS);
    return () => window.clearTimeout(timer);
  }, [highlighted]);

  useEffect(() => {
    if (plan?.target_duration_min != null) setTargetError(null);
  }, [plan?.target_duration_min]);

  if (builder.loading) return <SkeletonRows />;
  if (builder.loadError) {
    return builder.loadError.status === 404 ? (
      <StateMessage
        title="Plan not found"
        message="It may belong to another account or never existed."
      />
    ) : (
      <StateMessage
        kind="error"
        title="The plan could not be loaded"
        message={builder.loadError.userMessage}
        onRetry={builder.reload}
      />
    );
  }
  if (plan?.is_locked) return <LockedPlan plan={plan} />;

  function openPicker(phase: Phase) {
    setPickerPhase(phase);
    if (wide) document.getElementById('side-picker-q')?.focus();
    else setPickerOpen(true);
  }

  function showInPlan(warning: PlanWarning) {
    setCheckOpen(false);
    setHighlighted(new Set(warning.item_ids));
    const first = document.getElementById(`plan-item-${warning.item_ids[0]}`);
    first?.scrollIntoView?.({ behavior: 'smooth', block: 'center' });
  }

  function onDragEnd({ active, over }: DragEndEvent) {
    if (!plan || !over) return;
    const moving = plan.items.find((item) => item.id === active.id);
    if (!moving) return;
    let phase: Phase;
    let position: number;
    const overPhase = PHASES.find((p) => phaseDropId(p) === over.id);
    if (overPhase) {
      phase = overPhase;
      position = itemsOf(plan, phase).filter((item) => item.id !== moving.id).length + 1;
    } else {
      const target = plan.items.find((item) => item.id === over.id);
      if (!target) return;
      phase = target.phase;
      position = target.position;
    }
    if (phase === moving.phase && position === moving.position) return;
    builder.move(moving.id, phase, position);
  }

  async function finish(confirm: boolean) {
    if (!plan || plan.target_duration_min === null) {
      setTargetError('Set the target duration first.');
      targetRef.current?.querySelector('select')?.focus();
      return;
    }
    setFinishing(true);
    const result = await builder.finish(confirm);
    setFinishing(false);
    if (result === null) return;
    if (result.plan.status === 'reviewed') {
      setFinishWarnings(null);
      notify(`“${result.plan.title}” is ready`, 'info');
      navigate('/plans');
    } else {
      setFinishWarnings(result.warnings);
    }
  }

  const hasItems = (plan?.items.length ?? 0) > 0;
  const checkPanel = (withTitle: boolean) => (
    <PlanCheckPanel
      warnings={warnings}
      hasItems={hasItems}
      onShow={showInPlan}
      withTitle={withTitle}
    />
  );

  return (
    <div className="builder">
      {wide && (
        <aside className="card builder__library" aria-label="Library">
          <h2 className="card__title">Library</h2>
          <ExercisePicker
            idPrefix="side-picker"
            phase={pickerPhase}
            onPhase={setPickerPhase}
            onAdd={(exerciseId) => builder.add(exerciseId, pickerPhase)}
          />
        </aside>
      )}

      <div className="builder__plan">
        <Link to="/plans" className="breadcrumb">
          ‹ Plans
        </Link>
        <div className="builder__head">
          <PlanTitle key={plan?.id ?? 'new'} plan={plan} onRename={builder.rename} />
          {plan && (
            <span className="chip">
              Status: {plan.display_status === 'ready' ? 'Ready' : 'Draft'}
            </span>
          )}
          {plan && (
            <span className="muted builder__save" role="status">
              {SAVE_TEXT[builder.saveState]}
            </span>
          )}
        </div>

        <PlanDurationCard
          ref={targetRef}
          plan={plan}
          warnings={warnings}
          targetError={targetError}
          onTarget={builder.setTarget}
          onShowWarnings={() => setCheckOpen(true)}
        />

        <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
          {PHASES.map((phase) => (
            <PlanPhase
              key={phase}
              phase={phase}
              items={itemsOf(plan, phase)}
              highlighted={highlighted}
              onAdd={() => openPicker(phase)}
              onReps={(item, reps) => builder.change(item.id, { reps_count: reps })}
              onSide={(item, side) => builder.change(item.id, { side })}
              onRemove={(item) => builder.remove(item.id)}
            />
          ))}
        </DndContext>

        <div className="builder__footer">
          <p className="muted builder__hint">
            Changes are saved as you go. The plan stays a draft until you finish it — the final
            check runs then.
          </p>
          <Link to="/plans" className={buttonClass({ variant: 'secondary', size: 'large' })}>
            Save as draft
          </Link>
          <Button
            size="large"
            disabled={finishing || plan === null}
            onClick={() => void finish(false)}
          >
            Finish plan
          </Button>
        </div>
      </div>

      {wide && <aside className="card builder__check">{checkPanel(true)}</aside>}

      {pickerOpen && (
        <Dialog title="Add exercise" fullScreen onClose={() => setPickerOpen(false)}>
          <ExercisePicker
            idPrefix="dialog-picker"
            phase={pickerPhase}
            onPhase={setPickerPhase}
            onAdd={(exerciseId) => builder.add(exerciseId, pickerPhase)}
          />
        </Dialog>
      )}
      {checkOpen && (
        <Dialog
          title="Plan check"
          titleExtra={
            warnings && warnings.length > 0 ? (
              <span className="chip chip--keep-in-mind">{plural(warnings.length, 'warning')}</span>
            ) : undefined
          }
          onClose={() => setCheckOpen(false)}
        >
          {checkPanel(false)}
        </Dialog>
      )}
      {finishWarnings && (
        <Dialog
          title={`Finish with ${plural(finishWarnings.length, 'warning')}?`}
          onClose={() => setFinishWarnings(null)}
        >
          <p className="muted">{plural(finishWarnings.length, 'warning')} remain:</p>
          <ul className="finish-warnings">
            {countByRule(finishWarnings).map(([rule, count]) => (
              <li key={rule}>
                <span aria-hidden="true">⚠ </span>
                {RULE_TITLE[rule]}
                {count > 1 && <span className="muted"> · {count}</span>}
              </li>
            ))}
          </ul>
          <p className="muted">
            Warnings don’t block anything. You can fix them later — any change moves the plan back
            to Draft.
          </p>
          <div className="dialog__actions">
            <Button size="large" block disabled={finishing} onClick={() => void finish(true)}>
              Finish anyway
            </Button>
            <Button variant="secondary" size="large" block onClick={() => setFinishWarnings(null)}>
              Back to plan
            </Button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
