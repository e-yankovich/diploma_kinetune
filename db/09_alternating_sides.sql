-- =====================================================================
-- Kinetune — alternating sides (migration 0008; decided 28 Dec 2026)
-- An item with side 'both' of an asymmetric exercise is done alternating:
-- right, left, right, left. Its repetitions are the total of both sides
-- (before: per side, and the duration was doubled), so their number is
-- even. Items with side left or right count their own side.
-- Existing items keep their meaning and their duration: "10 per side"
-- becomes "20 in total".
-- =====================================================================

SET search_path TO kinetune;

-- 1. The duration formula: no doubling. The signature stays, the views use it.
CREATE OR REPLACE FUNCTION item_duration_sec(p_reps_count integer, p_rep_duration_sec integer,
                                             p_is_symmetric boolean, p_side side)
RETURNS integer
LANGUAGE sql IMMUTABLE PARALLEL SAFE
RETURN p_reps_count * p_rep_duration_sec;

-- 2. Convert the data. The triggers are off only here: the plans, also the
--    locked ones, do not really change (same exercises, same duration).
ALTER TABLE plan_item      DISABLE TRIGGER USER;
ALTER TABLE recommendation DISABLE TRIGGER USER;

UPDATE plan_item pi
   SET reps_count = pi.reps_count * 2
  FROM exercise e
 WHERE e.id = pi.exercise_id AND NOT e.is_symmetric AND pi.side = 'both';

UPDATE recommendation r
   SET candidate_reps_count = r.candidate_reps_count * 2
  FROM plan_item pi, exercise c
 WHERE pi.id = r.plan_item_id AND pi.side = 'both'
   AND c.id = r.candidate_exercise_id AND NOT c.is_symmetric;

-- the numbers inside the stored explanation follow the converted ones
UPDATE recommendation r
   SET explanation = regexp_replace(r.explanation, '\d+ repetitions instead of \d+',
                                    r.candidate_reps_count || ' repetitions instead of ' || pi.reps_count)
  FROM plan_item pi
 WHERE pi.id = r.plan_item_id AND pi.side = 'both' AND r.candidate_exercise_id IS NOT NULL;

ALTER TABLE plan_item      ENABLE TRIGGER USER;
ALTER TABLE recommendation ENABLE TRIGGER USER;

-- 3. DQ25 as before, DQ45: an alternating item has an even number of repetitions
CREATE OR REPLACE FUNCTION fn_plan_item_side()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    v_is_symmetric boolean;
BEGIN
    SELECT e.is_symmetric INTO v_is_symmetric FROM exercise e WHERE e.id = NEW.exercise_id;
    IF NEW.side <> 'both' AND v_is_symmetric THEN
        RAISE EXCEPTION 'Exercise % is symmetric: side must be both', NEW.exercise_id
            USING ERRCODE = 'P0001', HINT = 'DQ25';
    END IF;
    IF NEW.side = 'both' AND NOT v_is_symmetric AND NEW.reps_count % 2 <> 0 THEN
        RAISE EXCEPTION 'Exercise % alternates sides: the number of repetitions must be even', NEW.exercise_id
            USING ERRCODE = 'P0001', HINT = 'DQ45';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_plan_item_side() FROM PUBLIC;

DROP TRIGGER trg_plan_item_side ON plan_item;
CREATE TRIGGER trg_plan_item_side
    BEFORE INSERT OR UPDATE OF exercise_id, side, reps_count ON plan_item
    FOR EACH ROW EXECUTE FUNCTION fn_plan_item_side();

CREATE FUNCTION fn_recommendation_alternating_reps()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
BEGIN
    IF NEW.candidate_reps_count % 2 <> 0
       AND (SELECT pi.side = 'both' FROM plan_item pi WHERE pi.id = NEW.plan_item_id)
       AND NOT (SELECT e.is_symmetric FROM exercise e WHERE e.id = NEW.candidate_exercise_id) THEN
        RAISE EXCEPTION 'Candidate exercise % alternates sides: the number of repetitions must be even',
                        NEW.candidate_exercise_id
            USING ERRCODE = 'P0001', HINT = 'DQ45';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_recommendation_alternating_reps() FROM PUBLIC;

CREATE TRIGGER trg_recommendation_alternating_reps
    BEFORE INSERT OR UPDATE OF plan_item_id, candidate_exercise_id, candidate_reps_count ON recommendation
    FOR EACH ROW EXECUTE FUNCTION fn_recommendation_alternating_reps();

-- 4. Rule texts
UPDATE rule SET description =
    'An asymmetric exercise is performed on both sides within the same phase. '
    'An alternating item (right, left, right, left) satisfies the rule by itself: its repetitions are the total of both sides, '
    'so their number is even. '
    'An item for the left side needs an item for the right side of the same exercise in that phase, and the other way round; '
    'repetitions are not compared.'
 WHERE id = 7;

UPDATE rule SET description =
    'The calculated plan duration differs from the target duration of the plan by no more than 5 minutes. '
    'Duration = repetitions x repetition duration; the repetitions of an alternating item are the total of both sides. '
    'Skipped while the plan has no target duration.'
 WHERE id = 8;

UPDATE rule SET description = replace(replace(description,
    'The candidate keeps the repetitions of the original;',
    'The candidate keeps the repetitions of the original (an odd number becomes the next even one if the candidate alternates sides);'),
    'one at a time toward the target, at least 1 (both sides of a pair together)',
    'one at a time (two at a time if the candidate alternates sides) toward the target, at least 1 per side (both sides of a pair together)')
 WHERE id = 11;

-- 5. Comments
COMMENT ON FUNCTION item_duration_sec(integer, integer, boolean, side) IS
    'Item duration in seconds: reps x rep duration (an alternating item counts the reps of both sides together)';
COMMENT ON COLUMN plan_item.reps_count IS
    'Total number of repetitions of the item; even for an asymmetric exercise with side both (alternating sides, DQ45); an item with side left or right counts its own side';
