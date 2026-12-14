// Small coloured labels: one colour per value, the same everywhere in the app.
import type { ReactNode } from 'react';
import type { ExerciseMode, LoadLevel, VariationLevel } from '../types/api';
import { DIFFICULTY_LABEL, LEVEL_LABEL, LOAD_LABEL, MODE_LABEL } from '../utils/format';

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
  | 'accent';

export function Chip({ tone = 'neutral', children }: { tone?: ChipTone; children: ReactNode }) {
  return <span className={`chip chip--${tone}`}>{children}</span>;
}

const DIFFICULTY_TONE: Record<number, ChipTone> = { 1: 'easy', 2: 'medium', 3: 'hard' };
const LOAD_TONE: Record<LoadLevel, ChipTone> = { low: 'easy', medium: 'medium', high: 'hard' };
const LEVEL_TONE: Record<VariationLevel, ChipTone> = {
  easier: 'easy',
  same_level: 'neutral',
  harder: 'hard',
};

export function ModeChip({ value }: { value: ExerciseMode }) {
  return <Chip tone={value}>{MODE_LABEL[value]}</Chip>;
}

export function DifficultyChip({ value }: { value: number }) {
  return <Chip tone={DIFFICULTY_TONE[value] ?? 'neutral'}>{DIFFICULTY_LABEL[value] ?? value}</Chip>;
}

export function LoadChip({ value }: { value: LoadLevel }) {
  return <Chip tone={LOAD_TONE[value]}>{LOAD_LABEL[value]}</Chip>;
}

export function LevelChip({ value }: { value: VariationLevel }) {
  return <Chip tone={LEVEL_TONE[value]}>{LEVEL_LABEL[value]}</Chip>;
}
