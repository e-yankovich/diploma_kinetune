-- =====================================================================
-- Kinetune — recommendation rules (decided 17 Dec 2026, before plan step 7)
-- Applied by Alembic migration 0007; undone by 08_recommendation_rules_down.sql.
-- Manual run:  psql -v ON_ERROR_STOP=1 --single-transaction -f 08_recommendation_rules.sql
--
-- 1. Rule texts: the rule table is the source of truth for the rules
--    (author, 17 Dec 2026). The details of the plan check (decided
--    15 Dec 2026) and of the recommendations (17 Dec 2026) are added;
--    BR6 no longer checks the distance to the compensating exercise.
-- 2. A recommendation covers one place of the plan: one item, or a
--    left/right pair of the same exercise (pair_plan_item_id). It stores
--    the repetitions of the candidate, which may differ from the item's
--    to keep the plan within 5 minutes of its target (BR8).
-- 3. DQ01, DQ02 and the new DQ43 (pair and side consistency) in the
--    recommendation trigger; DQ33 covers both items of a pair.
-- 4. recommendation_factor: every check-in factor behind a recommendation
--    (several factors on one place give one recommendation).
-- 5. v_session_plan: the candidate's repetitions and the pair.
-- 6. Comments.
--
-- Rule IDs (DQ..) refer to data_dictionary.md §6. Replaced trigger
-- functions state SECURITY DEFINER and the search_path again (CREATE OR
-- REPLACE resets them); the down file restores the bodies of 02_triggers.sql.
-- =====================================================================

SET search_path TO kinetune;

-- ---------------------------------------------------------------------
-- 1. Rule texts (description = the rule; explanation = template shown to
--    the coach, placeholders filled by the backend, data_dictionary.md §4.1)
-- ---------------------------------------------------------------------
UPDATE rule SET description =
    'The plan has three phases in this order: warm-up, main part, cool-down. '
    'An empty plan gets only this warning; an empty phase is named, and the other rules still check the rest of the plan.'
 WHERE id = 1;

UPDATE rule SET description =
    'Every static exercise is preceded, in an earlier phase or earlier in the same phase, by at least one dynamic exercise '
    'for the same joint, muscle or body part. A stato-dynamic exercise does not count as dynamic. '
    'The body parts of the static exercise''s main joints and main muscles count; an earlier dynamic exercise that involves '
    'one of them with any of its joints or muscles (main or secondary) satisfies the rule. '
    'Exercises of the family "relaxation" are not checked.'
 WHERE id = 4;

UPDATE rule SET description =
    'Static exercises make up no more than 40% of the exercises in the main part. Stato-dynamic exercises are not counted as static. '
    'A left/right pair of one exercise counts as one exercise.'
 WHERE id = 5;

UPDATE rule SET description =
    'An exercise that requires compensation is followed, later in the class, by one of its compensating exercises; '
    'any one of the listed compensating exercises satisfies the rule, however far it comes. '
    'A compensating exercise before it does not count; for a left/right pair it follows the second item.',
                explanation =
    '"{exercise}" needs a compensating exercise later in the class, but none follows. Options: {options}.'
 WHERE id = 6;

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

UPDATE rule SET description =
    'Alternative. Each factor is counted separately: discomfort in a body part, low energy, poor sleep; '
    'base = participants present (the number of check-ins if it is higher); no check-ins, no recommendations. '
    'If from one participant up to less than 50% of the base report a factor, an alternative is proposed next to the original exercise for: '
    '(1) low energy or poor sleep: exercises with the balance starting pose and high-difficulty exercises; '
    '(2) discomfort in a body part: exercises with a high load on any joint (main or secondary) of that body part. '
    'The original stays in the plan and the alternative is shown next to it, one variant. '
    'The alternative keeps BR2, BR3, BR4, BR6 and BR7 (not BR5); for BR8 it counts as if it stood in place of the original.',
                explanation =
    '{factors}. "{candidate}" is offered next to "{exercise}" for those who need it: {reason}.'
 WHERE id = 9;

UPDATE rule SET description =
    'Replacement. Same conditions as BR9, when a factor is reported by at least 50% of the base and by at least two participants: '
    'the replacement of the exercise for the whole group is proposed, and only one variant is shown. '
    'The plan is checked from top to bottom; each place (one item, or a left/right pair of one exercise in one phase) gets at most '
    'one recommendation with all its factors: a replacement if any factor calls for one, otherwise an alternative. '
    'There is no limit on the number of recommendations; when more than half of the main part gets one, a general notice suggests another plan.',
                explanation =
    '{factors}. Replacing "{exercise}" with "{candidate}" for the whole group is suggested: {reason}.'
 WHERE id = 10;

UPDATE rule SET description =
    'Candidate. A candidate shares at least one main (target) muscle with the original and is its direct neighbour in the graphs: '
    'a member of one of its families or a direct regression (a progression edge from the candidate to the original); no chains. '
    'A progression of the original (a harder version) is never offered, even if it is also a variation. '
    'It is not an exercise already in the plan (the other side of its own left/right pair excepted) and not the candidate of a place above; '
    'for an item with one side, or a left/right pair, it is asymmetric. '
    'It takes the same place in the same phase and keeps BR1–BR8 for any set of the coach''s decisions on it and on the places above; '
    'it satisfies every factor of the place and adds no factor that the original does not trigger. '
    'Search is a cascade; on each step first a same-level variation (a family member with no progression edge in either direction), then a regression. '
    'Discomfort in a body part: (1) no load on its joints, (2) a lower load on its joints, (3) any regression. '
    'Low energy or poor sleep: balance exercise: (1) a variation without balance, (2) a regression without balance, (3) any regression; '
    'high-difficulty exercise: (1) a regression. With several factors, step N meets step N of every factor. '
    'Inside a step: a lower load on the reported body parts, the original''s own family before other families, the same starting pose, '
    'the same mode, more shared main muscles, fewer repetition changes, then the name. '
    'The candidate keeps the repetitions of the original; if the plan then leaves the target by more than 5 minutes, only the candidate''s '
    'repetitions change, one at a time toward the target, at least 1 (both sides of a pair together). '
    'If no step finds a candidate, a warning with general advice is shown (fewer repetitions, smaller amplitude, slower pace).',
                explanation =
    'No suitable substitute for "{exercise}" was found in the library ({factor}). Consider fewer repetitions, a smaller amplitude or a slower pace.'
 WHERE id = 11;

-- ---------------------------------------------------------------------
-- 2. recommendation: the pair and the candidate's repetitions
--    Existing candidates keep the repetitions of their item.
-- ---------------------------------------------------------------------
ALTER TABLE recommendation
    ADD COLUMN pair_plan_item_id         integer,
    ADD COLUMN candidate_reps_count      smallint,
    ADD COLUMN pair_candidate_reps_count smallint;

UPDATE recommendation r
   SET candidate_reps_count = pi.reps_count
  FROM plan_item pi
 WHERE pi.id = r.plan_item_id
   AND r.candidate_exercise_id IS NOT NULL;

ALTER TABLE recommendation
    ADD CONSTRAINT fk_recommendation_pair_plan_item
        FOREIGN KEY (pair_plan_item_id) REFERENCES plan_item (id) ON DELETE RESTRICT,
    ADD CONSTRAINT ck_recommendation_pair_item CHECK (pair_plan_item_id <> plan_item_id),
    -- a candidate always has its repetitions; a warning has none
    ADD CONSTRAINT ck_recommendation_candidate_reps
        CHECK ((candidate_reps_count IS NULL) = (candidate_exercise_id IS NULL)),
    -- the second side has its own repetitions exactly when there is a pair and a candidate
    ADD CONSTRAINT ck_recommendation_pair_reps
        CHECK ((pair_candidate_reps_count IS NULL) = (candidate_exercise_id IS NULL OR pair_plan_item_id IS NULL)),
    ADD CONSTRAINT ck_recommendation_reps
        CHECK (candidate_reps_count > 0 AND pair_candidate_reps_count > 0);

-- ---------------------------------------------------------------------
-- 3. DQ01, DQ02, DQ43: the items belong to the session's plan, the
--    candidate differs from the original; a pair is the left and the right
--    item of one exercise in one phase; a candidate for an item with one
--    side is asymmetric (a symmetric exercise has side both, DQ25).
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_recommendation_consistency()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    v_session_plan_id integer;
    v_item            plan_item%ROWTYPE;
    v_pair            plan_item%ROWTYPE;
BEGIN
    SELECT s.plan_id INTO v_session_plan_id FROM session s WHERE s.id = NEW.session_id;
    SELECT * INTO v_item FROM plan_item pi WHERE pi.id = NEW.plan_item_id;

    IF v_item.plan_id IS DISTINCT FROM v_session_plan_id THEN
        RAISE EXCEPTION 'Plan item % is not part of the plan of session %',
                        NEW.plan_item_id, NEW.session_id
            USING ERRCODE = 'P0001', HINT = 'DQ01';
    END IF;
    IF NEW.candidate_exercise_id = v_item.exercise_id THEN
        RAISE EXCEPTION 'Candidate exercise % is the same as the original', NEW.candidate_exercise_id
            USING ERRCODE = 'P0001', HINT = 'DQ02';
    END IF;

    IF NEW.pair_plan_item_id IS NOT NULL THEN
        SELECT * INTO v_pair FROM plan_item pi WHERE pi.id = NEW.pair_plan_item_id;
        IF v_pair.plan_id IS DISTINCT FROM v_session_plan_id THEN
            RAISE EXCEPTION 'Plan item % is not part of the plan of session %',
                            NEW.pair_plan_item_id, NEW.session_id
                USING ERRCODE = 'P0001', HINT = 'DQ01';
        END IF;
        IF v_pair.exercise_id <> v_item.exercise_id OR v_pair.phase <> v_item.phase
           OR ARRAY[v_item.side, v_pair.side] NOT IN (ARRAY['left', 'right']::side[], ARRAY['right', 'left']::side[]) THEN
            RAISE EXCEPTION 'Plan items % and % are not a left/right pair of one exercise in one phase',
                            NEW.plan_item_id, NEW.pair_plan_item_id
                USING ERRCODE = 'P0001', HINT = 'DQ43';
        END IF;
    END IF;

    IF v_item.side <> 'both'
       AND (SELECT e.is_symmetric FROM exercise e WHERE e.id = NEW.candidate_exercise_id) THEN
        RAISE EXCEPTION 'Candidate exercise % is symmetric; an item with one side needs an asymmetric candidate',
                        NEW.candidate_exercise_id
            USING ERRCODE = 'P0001', HINT = 'DQ43';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_recommendation_consistency() FROM PUBLIC;

DROP TRIGGER trg_recommendation_consistency ON recommendation;
CREATE TRIGGER trg_recommendation_consistency
    BEFORE INSERT OR UPDATE OF session_id, plan_item_id, pair_plan_item_id, candidate_exercise_id ON recommendation
    FOR EACH ROW EXECUTE FUNCTION fn_recommendation_consistency();

-- DQ33: at most one accepted replacement per plan item and session, also
-- when the item is the second item of a pair. The plan item rows are
-- locked, so two accepts for the same item wait for each other.
CREATE OR REPLACE FUNCTION fn_decision_single_replacement()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    v_session_id integer;
    v_items      integer[];
    v_form       recommendation_form;
    v_is_warning boolean;
BEGIN
    IF NEW.decision <> 'accepted' THEN
        RETURN NEW;
    END IF;

    SELECT r.session_id, array_remove(ARRAY[r.plan_item_id, r.pair_plan_item_id], NULL), r.form, r.is_warning
      INTO v_session_id, v_items, v_form, v_is_warning
      FROM recommendation r
     WHERE r.id = NEW.recommendation_id;

    IF v_form <> 'replacement' OR v_is_warning THEN
        RETURN NEW;
    END IF;

    PERFORM 1 FROM plan_item pi WHERE pi.id = ANY (v_items) ORDER BY pi.id FOR NO KEY UPDATE;

    IF EXISTS (SELECT 1
                 FROM recommendation r
                 JOIN recommendation_decision d ON d.recommendation_id = r.id
                WHERE r.session_id = v_session_id
                  AND (r.plan_item_id = ANY (v_items) OR r.pair_plan_item_id = ANY (v_items))
                  AND r.form = 'replacement'
                  AND NOT r.is_warning
                  AND d.decision = 'accepted'
                  AND r.id <> NEW.recommendation_id) THEN
        RAISE EXCEPTION 'Plan item(s) % already have an accepted replacement in session %', v_items, v_session_id
            USING ERRCODE = 'P0001', HINT = 'DQ33';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_decision_single_replacement() FROM PUBLIC;

-- ---------------------------------------------------------------------
-- 4. recommendation_factor: the check-in factors behind a recommendation.
--    The base (participants present, or check-ins if more) is not stored:
--    it follows from the session, and a changed number of participants
--    recalculates the recommendations.
-- ---------------------------------------------------------------------
CREATE TYPE checkin_factor AS ENUM ('discomfort', 'low_energy', 'poor_sleep');

CREATE TABLE recommendation_factor (
    id                 integer        GENERATED ALWAYS AS IDENTITY,
    recommendation_id  integer        NOT NULL,
    factor             checkin_factor NOT NULL,
    body_area_id       smallint,
    affected_count     smallint       NOT NULL,
    CONSTRAINT pk_recommendation_factor PRIMARY KEY (id),
    CONSTRAINT ck_recommendation_factor_body_area
        CHECK ((factor = 'discomfort') = (body_area_id IS NOT NULL)),
    CONSTRAINT ck_recommendation_factor_affected CHECK (affected_count > 0),
    CONSTRAINT fk_recommendation_factor_recommendation
        FOREIGN KEY (recommendation_id) REFERENCES recommendation (id) ON DELETE CASCADE,
    CONSTRAINT fk_recommendation_factor_body_area
        FOREIGN KEY (body_area_id) REFERENCES body_area (id) ON DELETE RESTRICT
);
-- one row per factor (a body part counts as its own factor); also the
-- index for reading the factors of a recommendation and for the cascade
CREATE UNIQUE INDEX uq_recommendation_factor
    ON recommendation_factor (recommendation_id, factor, COALESCE(body_area_id, 0));

-- written with the recommendations; deleted only with them (cascade,
-- guarded by DQ41); SELECT for app_read comes from the default privileges
GRANT INSERT ON recommendation_factor TO app_write;

-- ---------------------------------------------------------------------
-- 5. v_session_plan: an accepted replacement swaps the exercise of its
--    item, or of both items of a pair, with the candidate's repetitions.
--    New columns at the end: the item's own repetitions and the
--    repetitions of the accepted alternatives.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_session_plan AS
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
       COALESCE(rep.reps_count, pi.reps_count)                 AS reps_count,
       item_duration_sec(COALESCE(rep.reps_count, pi.reps_count), e.rep_duration_sec, e.is_symmetric, pi.side) AS duration_sec,
       pi.reps_count                                           AS original_reps_count,
       COALESCE(alt.reps_counts, '{}')                         AS alternative_reps_counts
  FROM session s
  JOIN plan_item pi ON pi.plan_id = s.plan_id
  -- accepted replacement (BR10): swaps the exercise of this item; at most
  -- one per item and session (trg_decision_single_replacement, DQ33)
  LEFT JOIN LATERAL (
        SELECT r.id AS recommendation_id, r.candidate_exercise_id,
               CASE WHEN r.plan_item_id = pi.id THEN r.candidate_reps_count
                    ELSE r.pair_candidate_reps_count END AS reps_count
          FROM recommendation r
          JOIN recommendation_decision d ON d.recommendation_id = r.id
         WHERE r.session_id = s.id
           AND (r.plan_item_id = pi.id OR r.pair_plan_item_id = pi.id)
           AND r.form = 'replacement'
           AND NOT r.is_warning
           AND d.decision = 'accepted'
  ) rep ON true
  -- accepted alternatives (BR9): shown next to the original, the item keeps its exercise
  LEFT JOIN LATERAL (
        SELECT array_agg(r.candidate_exercise_id ORDER BY r.id) AS exercise_ids,
               array_agg(CASE WHEN r.plan_item_id = pi.id THEN r.candidate_reps_count
                              ELSE r.pair_candidate_reps_count END ORDER BY r.id) AS reps_counts
          FROM recommendation r
          JOIN recommendation_decision d ON d.recommendation_id = r.id
         WHERE r.session_id = s.id
           AND (r.plan_item_id = pi.id OR r.pair_plan_item_id = pi.id)
           AND r.form = 'alternative'
           AND NOT r.is_warning
           AND d.decision = 'accepted'
  ) alt ON true
  -- warnings (BR11) change nothing; the duration is that of the effective exercise
  JOIN exercise e ON e.id = COALESCE(rep.candidate_exercise_id, pi.exercise_id);

-- ---------------------------------------------------------------------
-- 6. Comments
-- ---------------------------------------------------------------------
COMMENT ON TABLE recommendation IS
    'Suggestion for one place of a session plan (an item or a left/right pair), generated when the check-in is closed';
COMMENT ON COLUMN recommendation.plan_item_id IS
    'The item the recommendation is for; the first item of a left/right pair';
COMMENT ON COLUMN recommendation.pair_plan_item_id IS
    'The second item of a left/right pair of one exercise in one phase (DQ43); one card and one decision for both';
COMMENT ON COLUMN recommendation.candidate_reps_count IS
    'Repetitions of the candidate on plan_item_id: the item''s, or changed to keep the plan within 5 minutes of its target (BR8, BR11)';
COMMENT ON COLUMN recommendation.pair_candidate_reps_count IS
    'Repetitions of the candidate on pair_plan_item_id (the second side)';
COMMENT ON COLUMN recommendation.affected_count IS
    'Participants who reported the strongest factor = the highest affected_count of its recommendation_factor rows (DQ44)';
COMMENT ON COLUMN recommendation.rule_id IS
    'BR10 for a replacement, BR9 for an alternative, BR11 for a warning without a candidate';
COMMENT ON TYPE checkin_factor IS
    'Check-in factor counted by BR9/BR10: discomfort in a body part, low energy, poor sleep';
COMMENT ON TABLE recommendation_factor IS
    'Check-in factors behind a recommendation (several factors on one place give one recommendation)';
COMMENT ON COLUMN recommendation_factor.body_area_id IS
    'Body part of a discomfort factor; empty for low energy and poor sleep';
COMMENT ON COLUMN recommendation_factor.affected_count IS
    'Participants who reported this factor when the recommendation was calculated';
COMMENT ON COLUMN exercise_joint.is_primary IS
    'Main joint of the exercise; BR4 uses the main joints of a static exercise, BR9 uses every joint';
COMMENT ON VIEW v_session_plan IS
    'Concrete plan of a session: blueprint + accepted replacements (swap, with the candidate''s repetitions) and alternatives (next to the original); input of the BR1–BR8 session check';
