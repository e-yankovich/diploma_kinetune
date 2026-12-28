// /rules — the training rules in plain words: the plan check (the same titles as
// in the builder), when a change is suggested and how a substitute is chosen.
// Static text; the source is the `rule` table (db/03_reference_data.sql and
// db/08_recommendation_rules.sql), so a changed rule is changed here too.
import type { ReactNode } from 'react';
import { Card } from '../components/Card';
import { PageHeader } from '../components/PageHeader';
import { PLAN_CHECK_RULES, RULE_TITLE } from '../utils/planBuilder';

const PLAN_CHECK_TEXT: Record<number, ReactNode> = {
  1: 'A plan has a warm-up, a main part and a cool-down, in this order.',
  2: 'Static and stato-dynamic exercises do not belong in the warm-up.',
  3: 'Exercises of difficulty 3 are only for the main part.',
  4: 'Before each static exercise there is a dynamic one for the same joint, muscle or body part. Relaxation exercises are not checked.',
  5: 'Static exercises are at most 40% of the exercises in the main part. Stato-dynamic exercises do not count as static.',
  6: 'Some exercises need a compensating exercise. One of the options comes later in the class.',
  7: 'An exercise done on one side is also done on the other side, in the same phase. “Alternating” means right, left, right, left: the repetitions are the total of both sides, so only an even number is possible.',
  8: 'The calculated duration is within 5 minutes of the target duration of the plan.',
};

export function RulesPage() {
  return (
    <div className="page-narrow">
      <PageHeader title="Rules" />
      <div className="rules">
        <p className="rules__lead">
          The platform checks your plan and suggests changes by these rules. It never changes the
          plan by itself: every result is a suggestion, and you decide.
        </p>

        <Card className="about">
          <h2 className="card__title">Plan check</h2>
          <p>Runs while you build a plan. A broken rule gives a warning and never blocks you.</p>
          <dl className="rules__list" aria-label="Plan check rules">
            {PLAN_CHECK_RULES.map((rule) => (
              <div key={rule}>
                <dt>{RULE_TITLE[rule]}</dt>
                <dd>{PLAN_CHECK_TEXT[rule]}</dd>
              </div>
            ))}
          </dl>
        </Card>

        <Card className="about">
          <h2 className="card__title">When a change is suggested</h2>
          <p>
            After you close the check-in, each answer is counted separately. The count is compared
            with the number of participants present.
          </p>
          <dl className="rules__list" aria-label="Which exercises are affected">
            <div>
              <dt>Discomfort in a body part</dt>
              <dd>Affects exercises with a high load on a joint of this body part.</dd>
            </div>
            <div>
              <dt>Low energy or poor sleep</dt>
              <dd>Affects balance exercises and exercises of difficulty 3.</dd>
            </div>
          </dl>
          <p>The number of people decides what you see:</p>
          <dl className="rules__list" aria-label="Types of suggestions">
            <div>
              <dt>Alternative: fewer than half of the group</dt>
              <dd>
                The exercise stays, and another one is offered next to it for those who need it. One
                person is enough.
              </dd>
            </div>
            <div>
              <dt>Replacement: half of the group or more, at least two people</dt>
              <dd>Another exercise is suggested for the whole group.</dd>
            </div>
            <div>
              <dt>Advice: no suitable exercise in the library</dt>
              <dd>Fewer repetitions, a smaller amplitude or a slower pace.</dd>
            </div>
          </dl>
          <p>Without check-ins there are no suggestions.</p>
        </Card>

        <Card className="about">
          <h2 className="card__title">How a substitute is chosen</h2>
          <ul>
            <li>It comes only from the exercise library.</li>
            <li>It works at least one of the same main muscles.</li>
            <li>It is from the same family or is an easier version, and never a harder one.</li>
            <li>It is not in the plan yet.</li>
            <li>It fits every reported problem of this exercise and adds no new one.</li>
            <li>It keeps to the plan check rules and takes the same place in the class.</li>
            <li>
              Repetitions stay the same. They change only when the class would become too long or
              too short.
            </li>
          </ul>
          <p>
            For discomfort, the platform first looks for an exercise with no load on this body part,
            then for one with a lower load, then for any easier version.
          </p>
        </Card>
      </div>
    </div>
  );
}
