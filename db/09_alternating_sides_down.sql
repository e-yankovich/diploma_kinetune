-- =====================================================================
-- Kinetune — undo of 09_alternating_sides.sql (downgrade of migration 0008)
-- Repetitions of an item with side 'both' are per side again and its
-- duration is doubled; the durations of all plans stay the same.
-- =====================================================================

SET search_path TO kinetune;

-- 4. rule texts of 08_recommendation_rules.sql
UPDATE rule SET description =
    'An asymmetric exercise is performed on both sides within the same phase. '
    'An item for the left side needs an item for the right side of the same exercise in that phase, and the other way round; '
    'an item for both sides satisfies the rule by itself; repetitions are not compared.'
 WHERE id = 7;

UPDATE rule SET description =
    'The calculated plan duration differs from the target duration of the plan by no more than 5 minutes. '
    'Duration = repetitions x repetition duration, x2 for an asymmetric exercise planned on both sides in one item. '
    'Skipped while the plan has no target duration.'
 WHERE id = 8;

UPDATE rule SET description = replace(replace(description,
    'The candidate keeps the repetitions of the original (an odd number becomes the next even one if the candidate alternates sides);',
    'The candidate keeps the repetitions of the original;'),
    'one at a time (two at a time if the candidate alternates sides) toward the target, at least 1 per side (both sides of a pair together)',
    'one at a time toward the target, at least 1 (both sides of a pair together)')
 WHERE id = 11;

-- 3. triggers
DROP TRIGGER trg_recommendation_alternating_reps ON recommendation;
DROP FUNCTION fn_recommendation_alternating_reps();

CREATE OR REPLACE FUNCTION fn_plan_item_side()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
BEGIN
    IF NEW.side <> 'both'
       AND (SELECT e.is_symmetric FROM exercise e WHERE e.id = NEW.exercise_id) THEN
        RAISE EXCEPTION 'Exercise % is symmetric: side must be both', NEW.exercise_id
            USING ERRCODE = 'P0001', HINT = 'DQ25';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_plan_item_side() FROM PUBLIC;

DROP TRIGGER trg_plan_item_side ON plan_item;
CREATE TRIGGER trg_plan_item_side
    BEFORE INSERT OR UPDATE OF exercise_id, side ON plan_item
    FOR EACH ROW EXECUTE FUNCTION fn_plan_item_side();

-- 2. data: total -> per side
ALTER TABLE plan_item      DISABLE TRIGGER USER;
ALTER TABLE recommendation DISABLE TRIGGER USER;

UPDATE plan_item pi
   SET reps_count = pi.reps_count / 2
  FROM exercise e
 WHERE e.id = pi.exercise_id AND NOT e.is_symmetric AND pi.side = 'both';

UPDATE recommendation r
   SET candidate_reps_count = r.candidate_reps_count / 2
  FROM plan_item pi, exercise c
 WHERE pi.id = r.plan_item_id AND pi.side = 'both'
   AND c.id = r.candidate_exercise_id AND NOT c.is_symmetric;

UPDATE recommendation r
   SET explanation = regexp_replace(r.explanation, '\d+ repetitions instead of \d+',
                                    r.candidate_reps_count || ' repetitions instead of ' || pi.reps_count)
  FROM plan_item pi
 WHERE pi.id = r.plan_item_id AND pi.side = 'both' AND r.candidate_exercise_id IS NOT NULL;

ALTER TABLE plan_item      ENABLE TRIGGER USER;
ALTER TABLE recommendation ENABLE TRIGGER USER;

-- 1. the duration formula of 02_triggers.sql
CREATE OR REPLACE FUNCTION item_duration_sec(p_reps_count integer, p_rep_duration_sec integer,
                                             p_is_symmetric boolean, p_side side)
RETURNS integer
LANGUAGE sql IMMUTABLE PARALLEL SAFE
RETURN p_reps_count * p_rep_duration_sec
       * CASE WHEN NOT p_is_symmetric AND p_side = 'both' THEN 2 ELSE 1 END;

-- 5. comments
COMMENT ON FUNCTION item_duration_sec(integer, integer, boolean, side) IS
    'Item duration in seconds: reps x rep duration, x2 for an asymmetric exercise with side both';
COMMENT ON COLUMN plan_item.reps_count IS
    'Repetitions: per side for an asymmetric exercise, total for a symmetric one; duration is calculated, see item_duration_sec()';
