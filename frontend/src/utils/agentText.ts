// Texts of the AI parts of the preparation screen (Figma "9 · Prepare for class",
// states A–D).
import type { AgentRun, AgentRunStatus, SessionRecommendations } from '../types/api';

/** The longest wish the API takes. */
export const WISH_MAX = 300;

interface Stage {
  tools: string[];
  doing: string;
  done: string;
}

const STAGES: Stage[] = [
  {
    tools: ['get_group_report'],
    doing: 'Reading what the group reported',
    done: 'Read what the group reported',
  },
  {
    tools: ['get_allowed_exercises'],
    doing: 'Finding the allowed exercises',
    done: 'Found the allowed exercises',
  },
  {
    tools: ['check_set', 'submit_set'],
    doing: 'Checking the set against the plan rules',
    done: 'Checked the set against the plan rules',
  },
];

export interface RunStep {
  text: string;
  isDone: boolean;
}

/**
 * The steps of a run for the coach: the finished ones and the one that runs now. The
 * agent calls its tools in any order and many times; a later step means the earlier
 * ones are behind. The last step runs until the set is ready.
 */
export function runSteps(run: AgentRun): RunStep[] {
  const called = new Set(run.steps.map((s) => s.tool));
  const reached = STAGES.map((stage) => stage.tools.some((tool) => called.has(tool)));
  const current = Math.min(reached.lastIndexOf(true) + 1, STAGES.length - 1);
  return STAGES.slice(0, current + 1).map((stage, i) =>
    i < current ? { text: stage.done, isDone: true } : { text: stage.doing, isDone: false },
  );
}

/** The title after a run without a set; null when there is nothing to report. */
export function failedTitle(status: AgentRunStatus): string | null {
  if (status === 'timeout') return 'AI did not answer in time';
  if (status === 'outdated') return 'The class changed while AI was working';
  if (status === 'error' || status === 'step_limit') return 'AI could not prepare a set';
  return null;
}

/** How the AI set differs from the Rules set, under the switch. */
export function differenceText(ai: SessionRecommendations): string {
  const total = ai.items.length;
  const different = ai.items.filter((c) => !c.same_as_rules).length;
  if (different === 0) return 'AI chose the same exercises as Rules.';
  const verb = different === 1 ? 'differs' : 'differ';
  return (
    'AI chooses only from exercises the rules allow. ' +
    (total === 1
      ? 'Its suggestion differs from Rules.'
      : `${different} of ${total} suggestions ${verb} from Rules.`)
  );
}
