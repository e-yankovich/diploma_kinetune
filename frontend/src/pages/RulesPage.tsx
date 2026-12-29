// /rules — the training rules in plain words (Figma "Rules"): the plan check
// (the same titles as in the builder), the suggestions from the check-ins and
// how a substitute is chosen. Static text without rule codes; the source is the
// `rule` table (db/03, db/08, db/09 and db/10 SQL files), so a changed rule is
// changed here too.
import { useEffect, useState, type ReactNode } from 'react';
import arrowIcon from '../assets/icons/arrow-right.svg';
import checkIcon from '../assets/icons/check-circle.svg';
import crossIcon from '../assets/icons/cross-circle.svg';
import { Card } from '../components/Card';
import { PageHeader } from '../components/PageHeader';
import { RecTag } from '../components/RecTag';
import { PLAN_CHECK_RULES, RULE_TITLE } from '../utils/planBuilder';

const SECTIONS = [
  { id: 'plan-check', title: 'Plan check', short: 'Plan check' },
  { id: 'suggestions', title: 'Suggestions from check-ins', short: 'Suggestions' },
  { id: 'substitutes', title: 'How a substitute is chosen', short: 'Substitutes' },
];

const PLAN_CHECK_TEXT: Record<number, ReactNode> = {
  1: 'Warm-up, main part and cool-down, in this order. None of them is empty.',
  2: 'Static and stato-dynamic exercises don’t belong in the warm-up.',
  3: 'Difficulty 3 only in the main part, never in the warm-up or cool-down.',
  4: 'Before a static stretch comes a dynamic exercise for the same joint, muscle or body part. Relaxation exercises are not checked.',
  5: 'At most 65% of the exercises in the main part are static. Left and right count as one exercise. Stato-dynamic doesn’t count as static.',
  6: 'If an exercise needs a compensating one, at least one of its options comes later in the class.',
  7: 'An exercise for one side is also done on the other side, in the same phase. “Alternating” covers both sides: its reps are the total, so the number is even.',
  8: 'The plan takes the target time ± 5 min. Without a target this is not checked.',
};

const STEPS = [
  { title: 'Participants check in', text: 'Energy, sleep, discomfort. Anonymous.' },
  { title: 'Each factor is counted', text: 'For example “Knee · 3 of 8”.' },
  { title: 'You get suggestions', text: 'On the session page, before the class.' },
];

const TRIGGERS = [
  {
    factor: 'Discomfort in a body part',
    exercises: 'Exercises with a high load on a joint of that body part',
  },
  {
    factor: 'Low energy or poor sleep',
    exercises: 'Balance exercises and hard exercises (difficulty 3)',
  },
];

const ALWAYS = [
  'Works at least one of the same main muscles',
  'Is from the same family or is an easier version',
  'Takes the same place in the same phase',
  'Keeps to the plan check rules',
  'Fits everything the group reported about this exercise',
];
const NEVER = ['Is never harder than the original', 'Is never an exercise already in the plan'];

/** The section being read: the last one whose heading has passed the top of the window. */
function useCurrentSection(): string {
  const [current, setCurrent] = useState(SECTIONS[0].id);
  useEffect(() => {
    const update = () => {
      const page = document.documentElement;
      const atEnd =
        window.scrollY > 0 && window.scrollY + window.innerHeight >= page.scrollHeight - 2;
      const passed = SECTIONS.filter(
        ({ id }) => (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) <= 120,
      );
      const section = atEnd ? SECTIONS[SECTIONS.length - 1] : passed[passed.length - 1];
      setCurrent((section ?? SECTIONS[0]).id);
    };
    update();
    window.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', update);
    return () => {
      window.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  }, []);
  return current;
}

function Section({ index, lead, children }: { index: number; lead: string; children: ReactNode }) {
  const { id, title } = SECTIONS[index];
  return (
    <section className="rules-section" id={id} aria-labelledby={`${id}-title`}>
      <h2 className="rules-section__title" id={`${id}-title`}>
        {title}
      </h2>
      <p className="rules-section__lead">{lead}</p>
      {children}
    </section>
  );
}

export function RulesPage() {
  const current = useCurrentSection();
  return (
    <div className="rules">
      <div className="rules__intro">
        <PageHeader title="Rules" />
        <p className="rules__lead">
          Kinetune checks your plans and reads the group’s check-ins by these rules. It only
          suggests — nothing changes until you decide.
        </p>
        <div className="rules__decide">
          <h2 className="card__title">You always decide</h2>
          <p>
            Accept or decline every suggestion. Accepted changes apply only to this class — the plan
            itself stays the same for the next one.
          </p>
        </div>
      </div>

      <nav className="rules-toc" aria-label="On this page">
        <p className="rules-toc__title" aria-hidden="true">
          On this page
        </p>
        <ul>
          {SECTIONS.map(({ id, title, short }) => (
            <li key={id}>
              <a
                href={`#${id}`}
                aria-label={title}
                aria-current={current === id ? 'location' : undefined}
              >
                <span className="rules-toc__long">{title}</span>
                <span className="rules-toc__short">{short}</span>
              </a>
            </li>
          ))}
        </ul>
      </nav>

      <div className="rules__sections">
        <Section
          index={0}
          lead="Runs while you build a plan. A broken rule shows a warning in the plan check panel — it never blocks you."
        >
          <dl className="rules-grid" aria-label="Plan check rules">
            {PLAN_CHECK_RULES.map((rule) => (
              <div key={rule}>
                <dt>{RULE_TITLE[rule]}</dt>
                <dd>{PLAN_CHECK_TEXT[rule]}</dd>
              </div>
            ))}
          </dl>
        </Section>

        <Section
          index={1}
          lead="After you close the check-in, each factor is counted on its own and compared with the number of people at the class. Without check-ins there are no suggestions."
        >
          <ol className="rules-flow">
            {STEPS.map(({ title, text }, i) => (
              <li key={title}>
                {i > 0 && <img src={arrowIcon} alt="" width={20} height={20} />}
                <div className="rules-flow__step">
                  <span className="rules-flow__number">Step {i + 1}</span>
                  <strong>{title}</strong>
                  <span className="muted">{text}</span>
                </div>
              </li>
            ))}
          </ol>

          <Card className="rules-card">
            <h3 className="card__title">Which exercises get a suggestion</h3>
            <dl className="rules-triggers">
              {TRIGGERS.map(({ factor, exercises }) => (
                <div key={factor}>
                  <dt>{factor}</dt>
                  <dd>
                    <img src={arrowIcon} alt="" width={20} height={20} />
                    <span>{exercises}</span>
                  </dd>
                </div>
              ))}
            </dl>
          </Card>

          <Card className="rules-card">
            <h3 className="card__title">How strong the suggestion is</h3>
            <p className="rules-card__hint">
              Share of the people at the class who reported the factor
            </p>
            <div className="rules-scale" aria-hidden="true">
              <span className="rules-scale__under" />
              <span className="rules-scale__over" />
              <p>
                <span>1 person</span>
                <strong>50%</strong>
                <span>everyone</span>
              </p>
            </div>
            <div className="rules-tiers">
              <div>
                <RecTag kind="alternative" />
                <strong>From 1 person to under half</strong>
                <p>
                  The original stays, and another exercise is shown next to it for those who need
                  it.
                </p>
              </div>
              <div>
                <RecTag kind="replacement" />
                <strong>Half or more, and at least 2 people</strong>
                <p>One other exercise for the whole group instead of the original.</p>
              </div>
            </div>
          </Card>
        </Section>

        <Section
          index={2}
          lead="Only exercises linked to the original in the library are offered — never a random one."
        >
          <div className="rules-columns">
            <Card className="rules-card">
              <h3 className="card__title">Every substitute</h3>
              <ul className="rules-checks">
                {ALWAYS.map((text) => (
                  <li key={text}>
                    <img src={checkIcon} alt="" width={18} height={18} />
                    {text}
                  </li>
                ))}
                {NEVER.map((text) => (
                  <li key={text}>
                    <img src={crossIcon} alt="" width={18} height={18} />
                    {text}
                  </li>
                ))}
              </ul>
              <p className="rules-card__hint">
                The reps stay the same. They change only if the class would become too long or too
                short, or if both sides need an even number.
              </p>
            </Card>

            <Card className="rules-card">
              <h3 className="card__title">Search order for discomfort</h3>
              <p className="rules-card__hint">
                The next step is tried only if the one before finds nothing. Steps 1 and 2 look for
                the same level first, then for an easier version.
              </p>
              <ol className="rules-search">
                <li>No load on that body part</li>
                <li>Lower load on that body part</li>
                <li>Any easier version</li>
                <li>
                  Nothing found
                  <RecTag kind="warning" />
                </li>
              </ol>
              <p className="rules-card__hint">
                You get a “Keep in mind” card with general advice: fewer reps, a smaller range or a
                slower pace.
              </p>
              <p className="rules-card__hint">
                Low energy or poor sleep: for a balance exercise, first a version without balance,
                then any easier one. For a hard exercise, an easier version.
              </p>
            </Card>
          </div>
        </Section>
      </div>
    </div>
  );
}
