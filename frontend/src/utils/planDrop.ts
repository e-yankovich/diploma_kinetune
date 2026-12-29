// Where a dragged exercise lands in the plan builder. dnd-kit's closestCenter
// compares the centre of a whole phase with the centres of its items, so an
// item dropped near the middle of a phase could go to its end. Here the
// pointer decides: first the phase, then the place between its items.
import {
  closestCenter,
  type ClientRect,
  type CollisionDetection,
  type UniqueIdentifier,
} from '@dnd-kit/core';

interface Box {
  id: UniqueIdentifier;
  rect: ClientRect;
}

const middle = (box: Box) => box.rect.top + box.rect.height / 2;
const distance = (box: Box, y: number) => Math.max(box.rect.top - y, y - box.rect.bottom, 0);
/** The box with the smallest distance, the first of equal ones. The list is not empty. */
const nearest = (boxes: Box[], away: (box: Box) => number) =>
  boxes.reduce((best, box) => (away(box) < away(best) ? box : best), boxes[0]);

/**
 * The id under the pointer: an item (the dragged one takes its place) or a
 * phase (the end of it, or an empty phase).
 */
export function dropTarget(
  y: number,
  activeId: UniqueIdentifier,
  phases: Box[],
  items: Box[],
): UniqueIdentifier | null {
  if (phases.length === 0) return null;
  const phase = nearest(phases, (p) => distance(p, y));
  const inside = items
    .filter((i) => middle(i) >= phase.rect.top && middle(i) <= phase.rect.bottom)
    .sort((a, b) => a.rect.top - b.rect.top);
  if (inside.some((i) => i.id === activeId)) {
    // inside its own phase the rows move aside: the nearest row gives the place
    return nearest(inside, (i) => Math.abs(middle(i) - y)).id;
  }
  // from another phase: before the first item below the pointer, else at the end
  return inside.find((i) => middle(i) > y)?.id ?? phase.id;
}

export const planCollision: CollisionDetection = (args) => {
  // the keyboard has no pointer: the arrows go from row to row
  if (!args.pointerCoordinates) return closestCenter(args);
  const boxes = args.droppableContainers.flatMap(({ id }) => {
    const rect = args.droppableRects.get(id);
    return rect ? [{ id, rect }] : [];
  });
  // ids of phases are texts ("phase:main"), ids of items are numbers
  const target = dropTarget(
    args.pointerCoordinates.y,
    args.active.id,
    boxes.filter((b) => typeof b.id === 'string'),
    boxes.filter((b) => typeof b.id === 'number'),
  );
  return target === null ? [] : [{ id: target }];
};
