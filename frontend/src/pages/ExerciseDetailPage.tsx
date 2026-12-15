// /library/exercises/:id — one exercise (Figma "Exercise detail"): chips with the
// main facts, description, muscles and joint load, families (links to the
// filtered list), easier and harder versions, compensating exercises.
import { Link, useParams } from 'react-router-dom';
import { Card } from '../components/Card';
import { Chip, DifficultyChip, ModeChip } from '../components/Chip';
import { JointLoadList } from '../components/JointLoad';
import { RelatedList } from '../components/RelatedList';
import { SkeletonCard } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { useExercise, useFamilies } from '../hooks/useLibrary';
import { useOpenFamily } from '../hooks/useOpenFamily';
import type { ExerciseDetail, MuscleRef } from '../types/api';
import { humanize, poseLabel } from '../utils/format';

function MuscleChips({ muscles, tone }: { muscles: MuscleRef[]; tone: 'accent' | 'neutral' }) {
  return (
    <ul className="chip-list">
      {muscles.map((m) => (
        <li key={m.muscle}>
          <Chip tone={tone}>{humanize(m.muscle)}</Chip>
        </li>
      ))}
    </ul>
  );
}

function MusclesAndJoints({ data }: { data: ExerciseDetail }) {
  const main = data.muscles.filter((m) => m.is_primary);
  const secondary = data.muscles.filter((m) => !m.is_primary);
  return (
    <Card title="Muscles and joints">
      {data.muscles.length === 0 && <p className="muted">No muscles (relaxation exercise).</p>}
      {main.length > 0 && (
        <>
          <h3 className="overline">Main muscles (stretched)</h3>
          <MuscleChips muscles={main} tone="accent" />
        </>
      )}
      {secondary.length > 0 && (
        <>
          <h3 className="overline">Secondary</h3>
          <MuscleChips muscles={secondary} tone="neutral" />
        </>
      )}
      <h3 className="overline">Joint load</h3>
      {data.joints.length === 0 ? (
        <p className="muted">No joint load.</p>
      ) : (
        <>
          <JointLoadList joints={data.joints} />
          <p className="hint">
            High load on a joint is what makes this exercise get a recommendation when people report
            discomfort there.
          </p>
        </>
      )}
    </Card>
  );
}

function Families({ names }: { names: string[] }) {
  const families = useFamilies();
  const openFamily = useOpenFamily();
  const idByName = new Map((families.data ?? []).map((f) => [f.name, f.id]));
  return (
    <Card title="Families">
      {names.length === 0 ? (
        <p className="muted">This exercise is in no family.</p>
      ) : (
        <ul className="chip-list">
          {names.map((name) => {
            const id = idByName.get(name);
            return (
              <li key={name}>
                {id === undefined ? (
                  <Chip>{name}</Chip>
                ) : (
                  <button
                    type="button"
                    className="chip-link"
                    aria-label={`Exercises of the family ${name}`}
                    onClick={() => openFamily(id)}
                  >
                    {name}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

function EasierAndHarder({ data }: { data: ExerciseDetail }) {
  // variations that are also a regression or a progression are already listed there
  const sameLevel = data.variations.filter((v) => v.level === 'same_level');
  const none =
    data.regressions.length === 0 && data.progressions.length === 0 && sameLevel.length === 0;
  return (
    <Card title="Easier and harder">
      {none && <p className="muted">No other version in the library.</p>}
      {data.regressions.length > 0 && (
        <>
          <h3 className="overline overline--easier">
            <span aria-hidden="true">↓ </span>Easier
          </h3>
          <RelatedList items={data.regressions} label="Easier versions" />
        </>
      )}
      {sameLevel.length > 0 && (
        <>
          <h3 className="overline">
            <span aria-hidden="true">= </span>Same level
          </h3>
          <RelatedList items={sameLevel} label="Same-level versions" />
        </>
      )}
      {data.progressions.length > 0 && (
        <>
          <h3 className="overline overline--harder">
            <span aria-hidden="true">↑ </span>Harder
          </h3>
          <RelatedList items={data.progressions} label="Harder versions" />
        </>
      )}
    </Card>
  );
}

function Compensation({ data }: { data: ExerciseDetail }) {
  return (
    <Card title="Compensation">
      {data.compensations.length === 0 ? (
        <p className="muted">No compensating exercise needed after this one.</p>
      ) : (
        <>
          <p className="muted">Later in the plan, do any one of these:</p>
          <RelatedList items={data.compensations} label="Compensating exercises" />
        </>
      )}
    </Card>
  );
}

export function ExerciseDetailPage() {
  const { id } = useParams();
  const exerciseId = Number(id);
  const valid = Number.isInteger(exerciseId) && exerciseId > 0;
  // invalid ids are not sent to the API (it would answer 422)
  const { data, error, loading, reload } = useExercise(valid ? exerciseId : -1);

  if (!valid || error?.status === 404 || error?.status === 422) {
    return (
      <StateMessage title="Exercise not found" message={`There is no exercise with id "${id}".`} />
    );
  }
  if (loading) return <SkeletonCard />;
  if (error || !data) {
    return (
      <StateMessage
        kind="error"
        title="The exercise could not be loaded"
        message={error?.userMessage}
        onRetry={reload}
      />
    );
  }

  return (
    <article className="detail">
      {/* desktop only: on mobile the top bar has the Back button */}
      <Link to="/library/exercises" className="breadcrumb" aria-label="Back to the library">
        <span aria-hidden="true">‹</span>Library
      </Link>
      <h1>{data.name}</h1>
      <ul className="chip-list detail__facts" aria-label="Main facts">
        <li>
          <ModeChip value={data.mode} />
        </li>
        <li>
          <DifficultyChip value={data.difficulty} />
        </li>
        <li>
          <Chip tone="plain">{poseLabel(data.starting_pose)}</Chip>
        </li>
        <li>
          <Chip tone="plain">{data.is_symmetric ? 'Symmetric' : 'Asymmetric · per side'}</Chip>
        </li>
        <li>
          <Chip tone="plain">{data.rep_duration_sec} s / rep</Chip>
        </li>
      </ul>
      {!data.is_active && (
        <p className="notice">This exercise is inactive: it is not offered as a candidate.</p>
      )}
      <div className="detail__columns">
        <div className="detail__column">
          {data.description && (
            <Card title="Description">
              <p className="description">{data.description}</p>
            </Card>
          )}
          <MusclesAndJoints data={data} />
        </div>
        <div className="detail__column">
          <Families names={data.families} />
          <EasierAndHarder data={data} />
          <Compensation data={data} />
        </div>
      </div>
    </article>
  );
}
