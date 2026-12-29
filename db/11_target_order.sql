-- =====================================================================
-- Kinetune — order of the target muscles, gentler candidates (migration 0010;
-- decided by the author 29 Dec 2026, after the trial class)
--
-- 1. exercise_muscle.target_order: 1 = the main goal of the exercise, 2 = the
--    second one, … ("Main muscle 1–4" of the library workbook); NULL for a
--    secondary muscle. The order of existing rows is not known: they get the
--    order of the muscle ids until the next library import (--update).
-- 2. BR11: the candidate keeps the goal of the exercise and is a little
--    easier, not the easiest one. Replaces the cascade "no load, lower load,
--    any regression".
-- =====================================================================

SET search_path TO kinetune;

ALTER TABLE exercise_muscle ADD COLUMN target_order smallint;

UPDATE exercise_muscle m
   SET target_order = o.n
  FROM (SELECT exercise_id, muscle_id,
               row_number() OVER (PARTITION BY exercise_id ORDER BY muscle_id) AS n
          FROM exercise_muscle WHERE is_primary) o
 WHERE o.exercise_id = m.exercise_id AND o.muscle_id = m.muscle_id;

ALTER TABLE exercise_muscle
    ADD CONSTRAINT ck_exercise_muscle_target_order
        CHECK (is_primary = (target_order IS NOT NULL) AND (target_order IS NULL OR target_order > 0)),
    ADD CONSTRAINT uq_exercise_muscle_target_order UNIQUE (exercise_id, target_order);

COMMENT ON COLUMN exercise_muscle.target_order IS
    'Order of the main (target) muscles: 1 = the main goal of the exercise; NULL for a secondary muscle. BR11 looks for a candidate with goal 1 first, then goal 2, …';

UPDATE rule SET description =
    'Candidate. A candidate is a direct neighbour of the original in the library graphs: a member of one of its families, or a direct regression '
    '(from another family only by a manual progression). It shares at least one main (target) muscle, is active, is not in the plan and not proposed for a place above; '
    'for an item with one side, or a left/right pair, it is asymmetric. '
    'It is never harder: no progression of the original and no higher difficulty. '
    'It takes the same place in the same phase and keeps BR1–BR8 for any set of the coach''s decisions on it and on the places above; '
    'it satisfies every factor of the place and adds no factor that the original does not trigger. '
    'Discomfort in a body part: its load on the joints of that part is lower than the original''s. '
    'Low energy or poor sleep: no high difficulty and no balance pose. '
    'The candidate keeps the goal and is a little easier, not the easiest one. The first in this order is taken: '
    '(1) the goal: it works the first main muscle of the original, else the second, and so on; '
    '(2) the difficulty: medium for a medium or high original, easy only if there is no other; '
    '(3) the same mode, but for a static exercise (except relaxation) only when an earlier exercise of the plan works this target muscle dynamically, otherwise dynamic first; (4) more shared main muscles; (5) the original''s own family; (6) symmetric for a symmetric original, asymmetric for an asymmetric one; (7) the same starting pose, else the pose of the exercise planned right before it in the class; '
    '(8) a lower load on the reported body parts; (9) fewer repetition changes; then the name. '
    'The candidate keeps the repetitions of the original (an odd number becomes the next even one if the candidate alternates sides); if the plan then leaves the target by more than 5 minutes, only the candidate''s '
    'repetitions change, one at a time (two at a time if the candidate alternates sides) toward the target, at least 1 per side (both sides of a pair together). '
    'If there is no candidate, a warning with general advice is shown (fewer repetitions, smaller amplitude, slower pace).'
 WHERE id = 11;
