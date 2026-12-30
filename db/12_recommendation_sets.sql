-- =====================================================================
-- Kinetune — two sets of recommendations, Rules and AI (decided 30 Dec 2026)
-- Applied by Alembic migration 0011; undone by 12_recommendation_sets_down.sql.
-- Manual run:  psql -v ON_ERROR_STOP=1 --single-transaction -f 12_recommendation_sets.sql
--
-- 1. agent_run: one run of the recommendation agent for a session, with the
--    coach's wish; agent_tool_call: its log (US4.5 AC1); agent_note: hints
--    that change nothing.
-- 2. recommendation.agent_run_id: empty = the Rules set, filled = the AI set.
--    session.recommendation_set: the set the class uses, chosen by the coach.
-- 3. v_used_recommendation: only the recommendations of the chosen set.
--    DQ32, DQ33, v_session_plan and the KPI K3 look at one set.
-- =====================================================================

SET search_path TO kinetune;

-- ---------------------------------------------------------------------
-- 1. The runs of the agent. No personal data of participants: the agent
--    gets only totals of the group (NFR7).
-- ---------------------------------------------------------------------
CREATE TYPE recommendation_set AS ENUM ('rules', 'ai');
CREATE TYPE agent_run_status   AS ENUM ('running', 'done', 'timeout', 'step_limit', 'error', 'outdated');

CREATE TABLE agent_run (
    id           integer          GENERATED ALWAYS AS IDENTITY,
    session_id   integer          NOT NULL,
    status       agent_run_status NOT NULL DEFAULT 'running',
    model        text             NOT NULL,
    wish         text,
    wish_answer  text,
    started_at   timestamptz      NOT NULL DEFAULT now(),
    finished_at  timestamptz,
    CONSTRAINT pk_agent_run PRIMARY KEY (id),
    CONSTRAINT uq_agent_run_session UNIQUE (session_id, id),   -- target of fk_recommendation_agent_run
    CONSTRAINT ck_agent_run_model       CHECK (btrim(model) <> ''),
    CONSTRAINT ck_agent_run_wish        CHECK (btrim(wish) <> '' AND length(wish) <= 300),
    CONSTRAINT ck_agent_run_wish_answer CHECK (wish_answer IS NULL OR (btrim(wish_answer) <> '' AND wish IS NOT NULL)),
    CONSTRAINT ck_agent_run_finished    CHECK ((status = 'running') = (finished_at IS NULL)),
    CONSTRAINT ck_agent_run_time        CHECK (finished_at >= started_at),
    CONSTRAINT fk_agent_run_session
        FOREIGN KEY (session_id) REFERENCES session (id) ON DELETE CASCADE
);
-- one run at a time per session, also for two clicks at once
CREATE UNIQUE INDEX uq_agent_run_running ON agent_run (session_id) WHERE status = 'running';

CREATE TABLE agent_tool_call (
    agent_run_id  integer  NOT NULL,
    seq           smallint NOT NULL,
    tool          text     NOT NULL,
    arguments     jsonb    NOT NULL,
    result        jsonb    NOT NULL,
    is_error      boolean  NOT NULL,
    duration_ms   integer  NOT NULL,
    CONSTRAINT pk_agent_tool_call PRIMARY KEY (agent_run_id, seq),
    CONSTRAINT ck_agent_tool_call_seq      CHECK (seq > 0),
    CONSTRAINT ck_agent_tool_call_duration CHECK (duration_ms >= 0),
    CONSTRAINT fk_agent_tool_call_run
        FOREIGN KEY (agent_run_id) REFERENCES agent_run (id) ON DELETE CASCADE
);

CREATE TABLE agent_note (
    agent_run_id  integer  NOT NULL,
    position      smallint NOT NULL,
    note          text     NOT NULL,
    CONSTRAINT pk_agent_note PRIMARY KEY (agent_run_id, position),
    CONSTRAINT ck_agent_note_position CHECK (position BETWEEN 1 AND 3),
    CONSTRAINT ck_agent_note_note     CHECK (btrim(note) <> ''),
    CONSTRAINT fk_agent_note_run
        FOREIGN KEY (agent_run_id) REFERENCES agent_run (id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 2. The set of a recommendation and the set of a class. The composite key
--    keeps a recommendation and its run in one session.
-- ---------------------------------------------------------------------
ALTER TABLE recommendation
    ADD COLUMN agent_run_id integer,
    ADD CONSTRAINT fk_recommendation_agent_run
        FOREIGN KEY (session_id, agent_run_id) REFERENCES agent_run (session_id, id) ON DELETE CASCADE,
    ADD CONSTRAINT ck_recommendation_agent_text
        CHECK (agent_run_id IS NULL OR explanation_source = 'llm');
CREATE INDEX ix_recommendation_agent_run ON recommendation (agent_run_id) WHERE agent_run_id IS NOT NULL;

ALTER TABLE session
    ADD COLUMN recommendation_set recommendation_set NOT NULL DEFAULT 'rules';

-- DQ46: the set is chosen while the class is being prepared; the AI set must
-- exist when the preparation is finished (fn_session_status below)
CREATE FUNCTION fn_session_recommendation_set()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
BEGIN
    IF NEW.recommendation_set IS DISTINCT FROM (CASE TG_OP WHEN 'UPDATE' THEN OLD.recommendation_set ELSE 'rules' END)
       AND (TG_OP = 'INSERT' OR OLD.status <> 'closed') THEN
        RAISE EXCEPTION 'The set of recommendations of session % can change only while the session is closed', NEW.id
            USING ERRCODE = 'P0001', HINT = 'DQ46';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_session_recommendation_set() FROM PUBLIC;
CREATE TRIGGER trg_session_recommendation_set
    BEFORE INSERT OR UPDATE OF recommendation_set ON session
    FOR EACH ROW EXECUTE FUNCTION fn_session_recommendation_set();

-- ---------------------------------------------------------------------
-- 3. One set counts
-- ---------------------------------------------------------------------
CREATE VIEW v_used_recommendation AS
SELECT r.*
  FROM recommendation r
  JOIN session s ON s.id = r.session_id
 WHERE (r.agent_run_id IS NOT NULL) = (s.recommendation_set = 'ai');

-- DQ32: every recommendation of the chosen set has a decision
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
           AND (r.agent_run_id IS NOT NULL) = (NEW.recommendation_set = 'ai')
           AND NOT EXISTS (SELECT 1 FROM recommendation_decision d WHERE d.recommendation_id = r.id);
        IF v_undecided > 0 THEN
            RAISE EXCEPTION 'Session % has % recommendation(s) without a decision', NEW.id, v_undecided
                USING ERRCODE = 'P0001', HINT = 'DQ32';
        END IF;
        IF NEW.recommendation_set = 'ai'
           AND NOT EXISTS (SELECT 1 FROM recommendation r
                            WHERE r.session_id = NEW.id AND r.agent_run_id IS NOT NULL) THEN
            RAISE EXCEPTION 'Session % has no AI set of recommendations', NEW.id
                USING ERRCODE = 'P0001', HINT = 'DQ46';
        END IF;
    END IF;

    IF OLD.status = 'open' THEN
        NEW.checkin_closed_at := now();
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_session_status() FROM PUBLIC;

-- DQ33: one accepted replacement per plan item within a set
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
    v_run_id     integer;
BEGIN
    IF NEW.decision <> 'accepted' THEN
        RETURN NEW;
    END IF;

    SELECT r.session_id, array_remove(ARRAY[r.plan_item_id, r.pair_plan_item_id], NULL), r.form, r.is_warning,
           r.agent_run_id
      INTO v_session_id, v_items, v_form, v_is_warning, v_run_id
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
                  AND r.agent_run_id IS NOT DISTINCT FROM v_run_id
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
          FROM v_used_recommendation r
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
          FROM v_used_recommendation r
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
      FROM v_used_recommendation r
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

-- ---------------------------------------------------------------------
-- 4. Privileges and comments. The log is written once: no UPDATE, no DELETE.
-- ---------------------------------------------------------------------
GRANT INSERT ON agent_run, agent_tool_call, agent_note TO app_write;
GRANT UPDATE (status, wish_answer, finished_at) ON agent_run TO app_write;
GRANT UPDATE (recommendation_set) ON session TO app_write;
GRANT SELECT ON v_used_recommendation TO app_read;

COMMENT ON TABLE agent_run IS
    'One run of the recommendation agent for a session (US4.5); a done run gives the AI set';
COMMENT ON COLUMN agent_run.status IS
    'running; done; timeout, step_limit, error = no set; outdated = the class changed while the agent worked';
COMMENT ON COLUMN agent_run.model IS 'Name of the language model';
COMMENT ON COLUMN agent_run.wish IS
    'What the coach asked to consider, free text sent to the language model; empty = no wish';
COMMENT ON COLUMN agent_run.wish_answer IS 'How the agent took the wish into account';
COMMENT ON TABLE agent_tool_call IS 'Log of the tool calls of a run (US4.5 AC1); only totals of the group';
COMMENT ON TABLE agent_note IS 'Hints of the agent about the whole class; they change nothing';
COMMENT ON COLUMN recommendation.agent_run_id IS
    'Empty = the Rules set; filled = the AI set, written by this run';
COMMENT ON COLUMN session.recommendation_set IS
    'The set of recommendations the class uses, chosen when the preparation is finished (DQ46)';
COMMENT ON VIEW v_used_recommendation IS
    'The recommendations of the set the class uses (Rules or AI); the other set only stays for comparison';
