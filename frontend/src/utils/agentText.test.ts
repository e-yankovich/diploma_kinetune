import { describe, expect, it } from 'vitest';
import { agentRun, aiRecommendations } from '../test/fixtures';
import { differenceText, failedTitle, runSteps } from './agentText';

const texts = (...tools: string[]) =>
  runSteps(agentRun({ steps: tools.map((tool) => ({ tool, is_error: false })) })).map(
    (s) => `${s.isDone ? '✓' : '…'} ${s.text}`,
  );

describe('runSteps', () => {
  it('starts with the first step and keeps the last one open until the set is ready', () => {
    expect(texts()).toEqual(['… Reading what the group reported']);
    expect(texts('get_class_plan', 'get_group_report')).toEqual([
      '✓ Read what the group reported',
      '… Finding the allowed exercises',
    ]);
    // the agent went back to an earlier tool: no step is lost
    expect(texts('check_set', 'get_allowed_exercises')).toEqual([
      '✓ Read what the group reported',
      '✓ Found the allowed exercises',
      '… Checking the set against the plan rules',
    ]);
  });
});

describe('differenceText', () => {
  it('counts the different suggestions', () => {
    const { items } = aiRecommendations();
    const same = items.map((c) => ({ ...c, same_as_rules: true }));
    const different = items.map((c) => ({ ...c, same_as_rules: false }));
    expect(differenceText(aiRecommendations({ items: same }))).toBe(
      'AI chose the same exercises as Rules.',
    );
    expect(differenceText(aiRecommendations({ items: different }))).toMatch(
      /2 of 2 suggestions differ from Rules\.$/,
    );
    expect(differenceText(aiRecommendations({ items: different.slice(0, 1) }))).toMatch(
      /Its suggestion differs from Rules\.$/,
    );
  });
});

describe('failedTitle', () => {
  it('names only runs without a set', () => {
    expect(failedTitle('done')).toBeNull();
    expect(failedTitle('running')).toBeNull();
    expect(failedTitle('step_limit')).toBe('AI could not prepare a set');
    expect(failedTitle('outdated')).toBe('The class changed while AI was working');
  });
});
