import { describe, expect, it } from 'vitest';
import { dropTarget } from './planDrop';

function box(id: string | number, top: number, height: number) {
  return { id, rect: { top, height, bottom: top + height, left: 0, right: 100, width: 100 } };
}

// the warm-up is empty; the main part has a header of 100 px and four rows of 70 px
const phases = [box('phase:warm_up', 0, 150), box('phase:main', 166, 400)];
const items = [box(1, 266, 70), box(2, 336, 70), box(3, 406, 70), box(4, 476, 70)];

describe('dropTarget', () => {
  it('puts an item of another phase between the rows where it is dropped', () => {
    expect(dropTarget(200, 9, phases, items)).toBe(1);
    expect(dropTarget(340, 9, phases, items)).toBe(2);
    // 366 is the middle of the whole phase: not its end
    expect(dropTarget(366, 9, phases, items)).toBe(2);
    expect(dropTarget(406, 9, phases, items)).toBe(3);
  });

  it('puts it at the end below the last row and into an empty phase', () => {
    expect(dropTarget(540, 9, phases, items)).toBe('phase:main');
    expect(dropTarget(50, 9, phases, items)).toBe('phase:warm_up');
  });

  it('takes the nearest row inside its own phase', () => {
    expect(dropTarget(366, 1, phases, items)).toBe(2);
    expect(dropTarget(700, 1, phases, items)).toBe(4);
  });
});
