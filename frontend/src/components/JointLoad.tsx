// Load of the exercise on its joints: a three-step bar per joint (low, medium,
// high) with the level in words, so the colour is never the only signal.
import type { JointLoad as JointLoadItem, LoadLevel } from '../types/api';
import { humanize, LOAD_LABEL } from '../utils/format';

const STEPS: Record<LoadLevel, number> = { low: 1, medium: 2, high: 3 };

export function JointLoadList({ joints }: { joints: JointLoadItem[] }) {
  return (
    <ul className="load-list">
      {joints.map((j) => (
        <li key={j.joint} className="load-list__item">
          <div className="load-list__head">
            <span>
              <span className="load-list__joint">{humanize(j.joint)}</span>{' '}
              <span className="load-list__role">{j.is_primary ? 'main' : 'secondary'}</span>
            </span>
            <span className="load-list__level">{LOAD_LABEL[j.load_level]}</span>
          </div>
          <span className={`load-bar load-bar--${j.load_level}`} aria-hidden="true">
            {[1, 2, 3].map((step) => (
              <span
                key={step}
                className={
                  step <= STEPS[j.load_level]
                    ? 'load-bar__step load-bar__step--on'
                    : 'load-bar__step'
                }
              />
            ))}
          </span>
        </li>
      ))}
    </ul>
  );
}
