-- =====================================================================
-- Kinetune — undo of 08_recommendation_rules.sql (downgrade of migration 0007)
-- Restores the rule texts of 03_reference_data.sql, the view and the
-- trigger functions of 02_triggers.sql (with the attributes that
-- 04_roles_privileges.sql gave them) and drops the objects 0007 created.
-- Pairs, candidate repetitions and factors of existing recommendations
-- are lost.
-- =====================================================================

SET search_path TO kinetune;

-- 6. comments
COMMENT ON TABLE recommendation IS 'Suggestion generated for a plan item when check-in closes';
COMMENT ON COLUMN recommendation.plan_item_id   IS NULL;
COMMENT ON COLUMN recommendation.affected_count IS NULL;
COMMENT ON COLUMN recommendation.rule_id        IS NULL;
COMMENT ON COLUMN exercise_joint.is_primary IS
    'Main joint of the exercise; used for sorting, filtering, display (not by the rules)';

-- 5. v_session_plan as in 02_triggers.sql (columns were added: drop and create)
DROP VIEW v_session_plan;
CREATE VIEW v_session_plan AS
SELECT s.id                                                    AS session_id,
       s.plan_id,
       pi.id                                                   AS plan_item_id,
       row_number() OVER (PARTITION BY s.id
                          ORDER BY pi.phase, pi.position)::integer AS seq,
       pi.phase,
       pi.position,
       COALESCE(rep.candidate_exercise_id, pi.exercise_id)     AS exercise_id,
       pi.exercise_id                                          AS original_exercise_id,
       (rep.recommendation_id IS NOT NULL)                     AS is_replaced,
       rep.recommendation_id                                   AS replacement_recommendation_id,
       COALESCE(alt.exercise_ids, '{}')                        AS alternative_exercise_ids,
       pi.side,
       pi.reps_count,
       item_duration_sec(pi.reps_count, e.rep_duration_sec, e.is_symmetric, pi.side) AS duration_sec
  FROM session s
  JOIN plan_item pi ON pi.plan_id = s.plan_id
  LEFT JOIN LATERAL (
        SELECT r.id AS recommendation_id, r.candidate_exercise_id
          FROM recommendation r
          JOIN recommendation_decision d ON d.recommendation_id = r.id
         WHERE r.session_id = s.id
           AND r.plan_item_id = pi.id
           AND r.form = 'replacement'
           AND NOT r.is_warning
           AND d.decision = 'accepted'
  ) rep ON true
  LEFT JOIN LATERAL (
        SELECT array_agg(r.candidate_exercise_id ORDER BY r.id) AS exercise_ids
          FROM recommendation r
          JOIN recommendation_decision d ON d.recommendation_id = r.id
         WHERE r.session_id = s.id
           AND r.plan_item_id = pi.id
           AND r.form = 'alternative'
           AND NOT r.is_warning
           AND d.decision = 'accepted'
  ) alt ON true
  JOIN exercise e ON e.id = COALESCE(rep.candidate_exercise_id, pi.exercise_id);
GRANT SELECT ON v_session_plan TO app_read;
COMMENT ON VIEW v_session_plan IS
    'Concrete plan of a session: blueprint + accepted replacements (swap) and alternatives (next to the original); input of the BR1–BR8 session check';

-- 4. factors
DROP TABLE recommendation_factor;
DROP TYPE checkin_factor;

-- 3. trigger functions as in 02_triggers.sql
CREATE OR REPLACE FUNCTION fn_decision_single_replacement()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    v_session_id integer;
    v_item_id    integer;
    v_form       recommendation_form;
    v_is_warning boolean;
BEGIN
    IF NEW.decision <> 'accepted' THEN
        RETURN NEW;
    END IF;

    SELECT r.session_id, r.plan_item_id, r.form, r.is_warning
      INTO v_session_id, v_item_id, v_form, v_is_warning
      FROM recommendation r
     WHERE r.id = NEW.recommendation_id;

    IF v_form <> 'replacement' OR v_is_warning THEN
        RETURN NEW;
    END IF;

    PERFORM 1 FROM plan_item pi WHERE pi.id = v_item_id FOR NO KEY UPDATE;

    IF EXISTS (SELECT 1
                 FROM recommendation r
                 JOIN recommendation_decision d ON d.recommendation_id = r.id
                WHERE r.session_id   = v_session_id
                  AND r.plan_item_id = v_item_id
                  AND r.form = 'replacement'
                  AND NOT r.is_warning
                  AND d.decision = 'accepted'
                  AND r.id <> NEW.recommendation_id) THEN
        RAISE EXCEPTION 'Plan item % already has an accepted replacement in session %', v_item_id, v_session_id
            USING ERRCODE = 'P0001', HINT = 'DQ33';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER trg_recommendation_consistency ON recommendation;
CREATE OR REPLACE FUNCTION fn_recommendation_consistency()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    v_item_plan_id    integer;
    v_item_exercise   integer;
    v_session_plan_id integer;
BEGIN
    SELECT pi.plan_id, pi.exercise_id INTO v_item_plan_id, v_item_exercise
      FROM plan_item pi WHERE pi.id = NEW.plan_item_id;
    SELECT s.plan_id INTO v_session_plan_id
      FROM session s WHERE s.id = NEW.session_id;

    IF v_item_plan_id IS DISTINCT FROM v_session_plan_id THEN
        RAISE EXCEPTION 'Plan item % is not part of the plan of session %',
                        NEW.plan_item_id, NEW.session_id
            USING ERRCODE = 'P0001', HINT = 'DQ01';
    END IF;
    IF NEW.candidate_exercise_id = v_item_exercise THEN
        RAISE EXCEPTION 'Candidate exercise % is the same as the original', NEW.candidate_exercise_id
            USING ERRCODE = 'P0001', HINT = 'DQ02';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_recommendation_consistency
    BEFORE INSERT OR UPDATE OF session_id, plan_item_id, candidate_exercise_id ON recommendation
    FOR EACH ROW EXECUTE FUNCTION fn_recommendation_consistency();

-- 2. the pair and the candidate's repetitions (constraints go with the columns)
ALTER TABLE recommendation
    DROP COLUMN pair_candidate_reps_count,
    DROP COLUMN candidate_reps_count,
    DROP COLUMN pair_plan_item_id;

-- 1. rule texts as in 03_reference_data.sql
UPDATE rule SET description = 'The plan has three phases in this order: warm-up, main part, cool-down.' WHERE id = 1;
UPDATE rule SET description = 'Every static exercise is preceded, in an earlier phase or earlier in the same phase, by at least one dynamic exercise for the same joint, muscle or body part. A stato-dynamic exercise does not count as dynamic.' WHERE id = 4;
UPDATE rule SET description = 'Static exercises make up no more than 40% of the exercises in the main part. Stato-dynamic exercises are not counted as static.' WHERE id = 5;
UPDATE rule SET description = 'An exercise that requires compensation is followed by one of its compensating exercises before the end of the class; any one of the listed compensating exercises satisfies the rule. If the nearest one comes more than five exercises later, the platform suggests moving it closer.',
                explanation = '"{exercise}" needs a compensating exercise later in the class: {problem}. Options: {options}.' WHERE id = 6;
UPDATE rule SET description = 'An asymmetric exercise is performed on both sides within the same phase.' WHERE id = 7;
UPDATE rule SET description = 'The calculated plan duration differs from the target class duration by no more than 5 minutes. Duration = repetitions x repetition duration, x2 for an asymmetric exercise planned on both sides in one item.' WHERE id = 8;
UPDATE rule SET description = 'Alternative. Each factor is counted separately: discomfort in a body part, low energy, poor sleep; base = participants present (the number of check-ins if it is higher). If from one participant up to less than 50% of the base report a factor, an alternative is proposed next to the original exercise for: (1) low energy or poor sleep: exercises with the balance starting pose and high-difficulty exercises; (2) discomfort in a body part: exercises with a high load on any joint of that body part.',
                explanation = '{affected} of {base} participants ({share}%) reported {factor}. "{candidate}" is offered next to "{exercise}" for those who need it: {reason}.' WHERE id = 9;
UPDATE rule SET description = 'Replacement. Same conditions as BR9, when a factor is reported by at least 50% of the base and by at least two participants: the replacement of the exercise for the whole group is proposed, and only one variant is shown.',
                explanation = '{affected} of {base} participants ({share}%) reported {factor}. Replacing "{exercise}" with "{candidate}" for the whole group is suggested: {reason}.' WHERE id = 10;
UPDATE rule SET description = 'Candidate. A candidate shares at least one main (target) muscle with the original, shares a family with it or is linked to it by manual progressions, takes the same place in the same phase and keeps the plan compliant with BR1–BR8. Candidates come only from the graphs: variations and regressions (progressions followed backwards); a progression of the original (a harder version) is never offered, even if it is also a variation. Search is a cascade; on each step first a same-level variation (no progression in either direction), then a regression. Discomfort in a body part: (1) no load on its joints, (2) a lower load on its joints, (3) any regression. Low energy or poor sleep: balance exercise: (1) a variation without balance, (2) a regression without balance, (3) any regression; high-difficulty exercise: (1) a regression. If no step finds a candidate, a warning with general advice is shown (fewer repetitions, smaller amplitude, slower pace).',
                explanation = 'No suitable substitute for "{exercise}" was found in the library ({factor}). Consider fewer repetitions, a smaller amplitude or a slower pace.' WHERE id = 11;
