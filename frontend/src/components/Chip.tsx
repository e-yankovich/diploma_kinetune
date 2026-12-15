// Small coloured labels: one colour per value, the same everywhere in the app.
import type { ReactNode } from 'react';
import type { ExerciseMode } from '../types/api';
import { DIFFICULTY_LABEL, MODE_LABEL } from '../utils/format';

export type ChipTone =
  | 'neutral'
  | 'dynamic'
  | 'static'
  | 'stato_dynamic'
  | 'easy'
  | 'medium'
  | 'hard'
  | 'ready'
  | 'locked'
  | 'accent'
  | 'plain';

export function Chip({ tone = 'neutral', children }: { tone?: ChipTone; children: ReactNode }) {
  return <span className={`chip chip--${tone}`}>{children}</span>;
}

const DIFFICULTY_TONE: Record<number, ChipTone> = { 1: 'easy', 2: 'medium', 3: 'hard' };

export function ModeChip({ value }: { value: ExerciseMode }) {
  return <Chip tone={value}>{MODE_LABEL[value]}</Chip>;
}

export function DifficultyChip({ value }: { value: number }) {
  return <Chip tone={DIFFICULTY_TONE[value] ?? 'neutral'}>{DIFFICULTY_LABEL[value] ?? value}</Chip>;
}
