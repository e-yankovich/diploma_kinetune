-- =====================================================================
-- Kinetune — undo of 12_recommendation_sets.sql (downgrade of migration 0011)
-- The AI sets, their decisions and the log of the agent are lost; a class
-- that used the AI set keeps its status, but has no accepted changes from it.
-- =====================================================================

SET search_path TO kinetune;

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

CREATE OR REPLACE VIEW v_session_kpi AS
WITH fb AS (
    SELECT session_id, count(*) AS feedback_count FROM feedback GROUP BY session_id
), rec AS (
    SELECT r.session_id,
           count(d.recommendation_id)                                 AS decided_count,
           count(d.recommendation_id) FILTER (WHERE d.decision = 'accepted') AS accepted_count
      FROM recommendation r
      LEFT JOIN recommendation_decision d ON d.recommendation_id = r.id
     GROUP BY r.session_id
)
SELECT s.id                                AS session_id,
       s.coach_id,
       s.group_name,
       s.starts_at,
       s.status,
       cs.participants_present,
       cs.checkin_count,
       cs.base_count,
       round(cs.checkin_count::numeric / nullif(cs.base_count, 0), 3)            AS k2_checkin_share,
       coalesce(rec.decided_count, 0)      AS decided_count,
       coalesce(rec.accepted_count, 0)     AS accepted_count,
       round(rec.accepted_count::numeric / nullif(rec.decided_count, 0), 3)     AS k3_accept_share,
       coalesce(fb.feedback_count, 0)      AS feedback_count,
       round(coalesce(fb.feedback_count, 0)::numeric / nullif(cs.base_count, 0), 3) AS k4_feedback_share
  FROM session s
  JOIN v_checkin_summary cs ON cs.session_id = s.id
  LEFT JOIN fb  ON fb.session_id  = s.id
  LEFT JOIN rec ON rec.session_id = s.id
 WHERE s.status <> 'open';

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

CREATE OR REPLACE FUNCTION fn_session_status()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    v_undecided integer;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'open' THEN
            RAISE EXCEPTION 'A new session must start with status open'
                USING ERRCODE = 'P0001', HINT = 'DQ04';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;

    IF (OLD.status, NEW.status) NOT IN (('open'::session_status,     'closed'::session_status),
                                        ('closed'::session_status,   'reviewed'::session_status),
                                        ('reviewed'::session_status, 'done'::session_status)) THEN
        RAISE EXCEPTION 'Session status cannot change from % to %', OLD.status, NEW.status
            USING ERRCODE = 'P0001', HINT = 'DQ04';
    END IF;

    IF NEW.status = 'reviewed' THEN
        SELECT count(*) INTO v_undecided
          FROM recommendation r
         WHERE r.session_id = NEW.id
           AND NOT EXISTS (SELECT 1 FROM recommendation_decision d WHERE d.recommendation_id = r.id);
        IF v_undecided > 0 THEN
            RAISE EXCEPTION 'Session % has % recommendation(s) without a decision', NEW.id, v_undecided
                USING ERRCODE = 'P0001', HINT = 'DQ32';
        END IF;
    END IF;

    IF OLD.status = 'open' THEN
        NEW.checkin_closed_at := now();
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_session_status() FROM PUBLIC;

DROP VIEW v_used_recommendation;
DROP TRIGGER trg_session_recommendation_set ON session;
DROP FUNCTION fn_session_recommendation_set();

-- the AI sets of finished classes too, so the delete guard (DQ41) is off meanwhile
ALTER TABLE recommendation DISABLE TRIGGER trg_recommendation_delete_guard;
ALTER TABLE recommendation_decision DISABLE TRIGGER trg_decision_delete_guard;
DELETE FROM recommendation WHERE agent_run_id IS NOT NULL;
ALTER TABLE recommendation ENABLE TRIGGER trg_recommendation_delete_guard;
ALTER TABLE recommendation_decision ENABLE TRIGGER trg_decision_delete_guard;

ALTER TABLE session DROP COLUMN recommendation_set;
ALTER TABLE recommendation
    DROP CONSTRAINT ck_recommendation_agent_text,
    DROP COLUMN agent_run_id;
DROP TABLE agent_note, agent_tool_call, agent_run;
DROP TYPE agent_run_status;
DROP TYPE recommendation_set;
