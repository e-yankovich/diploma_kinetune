-- =====================================================================
-- Kinetune — plan, session and account life cycle rules (decided 10 Dec 2026)
-- Applied by Alembic migration 0006; undone by 07_lifecycle_rules_down.sql.
-- Manual run:  psql -v ON_ERROR_STOP=1 --single-transaction -f 07_lifecycle_rules.sql
--
-- 1. Plan lock (DQ31): a plan is locked when the check-in of any session
--    that uses it is closed, not as soon as a session uses it.
-- 2. Closing a check-in needs a reviewed plan (DQ37).
-- 3. Session edits (DQ38): only while open; after the first check-in the
--    date is fixed (time zone of the studio, Europe/Vilnius).
--    Participants present (DQ39): set when the check-in is closed, then
--    changed only while the session is closed.
--    The backend may change the plan of a session: UPDATE (plan_id).
-- 4. Session delete (DQ40): only while open and without check-ins.
-- 5. Undo of decisions (DQ41): the backend may delete decisions and
--    recommendations, only while the session is closed.
-- 6. Password change (DQ42): app_user.password_changed_at, set by the
--    database whenever the password hash changes.
--
-- Rule IDs (DQ..) refer to data_dictionary.md §6. Trigger functions are
-- created SECURITY DEFINER with a fixed search_path here (as 04 does for
-- the older ones); CREATE OR REPLACE resets these attributes, so every
-- replaced function states them again. A new function is executable by
-- PUBLIC by default (the IN SCHEMA default privilege in 04 cannot remove
-- that global default), so EXECUTE is revoked explicitly.
-- =====================================================================

SET search_path TO kinetune;

-- ---------------------------------------------------------------------
-- 1. Plan lock (DQ31)
--    Locked = at least one session of the plan has left 'open' (its
--    check-in is closed: closed, reviewed or done). Until then the coach
--    may edit the plan; open and future sessions use the latest version.
--    Concurrency: an item change locks the plan row FOR UPDATE, closing a
--    check-in locks it FOR SHARE (section 2), so the two wait for each
--    other and the lock is never missed (data_integrity_and_transactions.md §3.4).
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION plan_is_locked(p_plan_id integer)
RETURNS boolean
LANGUAGE sql STABLE
SET search_path = kinetune, pg_temp
RETURN EXISTS (SELECT 1 FROM session s WHERE s.plan_id = p_plan_id AND s.status <> 'open');

COMMENT ON FUNCTION plan_is_locked(integer) IS
    'true when the check-in of any session that uses the plan is closed: its items and fields can no longer change';

-- Same rules as in 02_triggers.sql; only the lock message changes.
CREATE OR REPLACE FUNCTION fn_plan_status()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    v_fields_changed boolean;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'draft' THEN
            RAISE EXCEPTION 'A new plan must start with status draft'
                USING ERRCODE = 'P0001', HINT = 'DQ29';
        END IF;
        RETURN NEW;
    END IF;

    v_fields_changed := (NEW.coach_id, NEW.title, NEW.notes, NEW.target_duration_min)
                        IS DISTINCT FROM
                        (OLD.coach_id, OLD.title, OLD.notes, OLD.target_duration_min);

    IF NOT v_fields_changed AND NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;

    IF plan_is_locked(OLD.id) THEN
        RAISE EXCEPTION 'Plan % is locked: the check-in of a session that uses it is closed; duplicate it instead', OLD.id
            USING ERRCODE = 'P0001', HINT = 'DQ31';
    END IF;

    IF v_fields_changed THEN
        NEW.status := 'draft';
        RETURN NEW;
    END IF;

    IF NEW.status <> 'draft'
       AND (OLD.status, NEW.status) NOT IN (('draft'::plan_status,     'completed'::plan_status),
                                            ('completed'::plan_status, 'reviewed'::plan_status)) THEN
        RAISE EXCEPTION 'Plan status cannot change from % to %', OLD.status, NEW.status
            USING ERRCODE = 'P0001', HINT = 'DQ29';
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION fn_plan_item_guard()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    v_plan_id integer;
    v_status  plan_status;
BEGIN
    FOREACH v_plan_id IN ARRAY
        CASE TG_OP WHEN 'INSERT' THEN ARRAY[NEW.plan_id]
                   WHEN 'DELETE' THEN ARRAY[OLD.plan_id]
                   ELSE ARRAY(SELECT DISTINCT unnest(ARRAY[OLD.plan_id, NEW.plan_id])) END
    LOOP
        SELECT p.status INTO v_status FROM plan p WHERE p.id = v_plan_id FOR UPDATE;
        IF NOT FOUND THEN
            CONTINUE;          -- the plan itself is being deleted (cascade)
        END IF;
        IF plan_is_locked(v_plan_id) THEN
            RAISE EXCEPTION 'Plan % is locked: the check-in of a session that uses it is closed; duplicate it instead', v_plan_id
                USING ERRCODE = 'P0001', HINT = 'DQ31';
        END IF;
        IF v_status <> 'draft' THEN
            UPDATE plan SET status = 'draft' WHERE id = v_plan_id;
        END IF;
    END LOOP;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END;
$$;

-- ---------------------------------------------------------------------
-- 2. DQ37: the check-in of a session can be closed only while its plan
--    is 'reviewed'. The plan may have been edited after the session was
--    created (it is then 'draft' or 'completed' again); the coach finishes
--    the plan first. Locks the plan row FOR SHARE (see section 1).
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_session_close_plan_reviewed()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    v_status plan_status;
BEGIN
    SELECT p.status INTO v_status FROM plan p WHERE p.id = NEW.plan_id FOR SHARE;
    IF v_status IS DISTINCT FROM 'reviewed' THEN
        RAISE EXCEPTION 'The plan of session % has status %; finish the plan before closing the check-in',
                        NEW.id, coalesce(v_status::text, 'unknown')
            USING ERRCODE = 'P0001', HINT = 'DQ37';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_session_close_plan_reviewed() FROM PUBLIC;

CREATE TRIGGER trg_session_close_plan_reviewed
    BEFORE UPDATE OF status ON session
    FOR EACH ROW
    WHEN (OLD.status = 'open' AND NEW.status <> 'open')
    EXECUTE FUNCTION fn_session_close_plan_reviewed();

-- ---------------------------------------------------------------------
-- 3. DQ38, DQ39: what can change in a session, and when.
--    DQ38  Plan, group, date and time change only while the session is
--          'open'. After the first check-in the date is fixed: the time
--          can move only within the same day in the studio's time zone
--          (Europe/Vilnius). A new plan must be 'reviewed'
--          (trg_session_plan_reviewed, DQ30).
--    DQ39  Participants present is entered when the check-in is closed
--          (open -> closed, same statement) and can change only while the
--          session is 'closed' (the coach is preparing the class; the
--          backend recalculates the recommendations). From 'reviewed' on
--          ("Finish preparation", the class starts) it is fixed.
--    The UPDATE locks the session row, and a check-in locks it FOR SHARE
--    (fn_checkin_session_open), so "no check-in yet" cannot change while
--    this check runs.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_session_edit_guard()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    c_studio_tz constant text := 'Europe/Vilnius';
BEGIN
    IF (NEW.plan_id, NEW.group_name, NEW.starts_at)
       IS DISTINCT FROM (OLD.plan_id, OLD.group_name, OLD.starts_at) THEN
        IF OLD.status <> 'open' THEN
            RAISE EXCEPTION 'Session % has status %; it can be edited only while the check-in is open',
                            OLD.id, OLD.status
                USING ERRCODE = 'P0001', HINT = 'DQ38';
        END IF;
        IF (NEW.starts_at AT TIME ZONE c_studio_tz)::date <> (OLD.starts_at AT TIME ZONE c_studio_tz)::date
           AND EXISTS (SELECT 1 FROM checkin c WHERE c.session_id = OLD.id) THEN
            RAISE EXCEPTION 'Session % already has check-ins; its date cannot change, only the time on the same day',
                            OLD.id
                USING ERRCODE = 'P0001', HINT = 'DQ38';
        END IF;
    END IF;

    IF NEW.participants_present IS DISTINCT FROM OLD.participants_present
       AND NOT (OLD.status = 'closed' OR (OLD.status = 'open' AND NEW.status <> 'open')) THEN
        RAISE EXCEPTION 'Participants present of session % can be entered when the check-in is closed and changed only while the session is closed (now %)',
                        OLD.id, OLD.status
            USING ERRCODE = 'P0001', HINT = 'DQ39';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_session_edit_guard() FROM PUBLIC;

CREATE TRIGGER trg_session_edit_guard
    BEFORE UPDATE OF plan_id, group_name, starts_at, participants_present ON session
    FOR EACH ROW EXECUTE FUNCTION fn_session_edit_guard();

-- the backend changes the plan of an open session (checked by DQ30, DQ38)
GRANT UPDATE (plan_id) ON session TO app_write;

-- ---------------------------------------------------------------------
-- 4. DQ40: a session can be deleted only while it is 'open' and has no
--    check-ins. Later it is part of the class history (check-ins,
--    recommendations, decisions, KPIs). The DELETE locks the session row
--    and waits for a running check-in (FOR SHARE), so the check is safe.
--    Applies to every role, also to the maintenance roles.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_session_delete_guard()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
BEGIN
    IF OLD.status <> 'open' THEN
        RAISE EXCEPTION 'Session % has status %; only a session with an open check-in can be deleted',
                        OLD.id, OLD.status
            USING ERRCODE = 'P0001', HINT = 'DQ40';
    END IF;
    IF EXISTS (SELECT 1 FROM checkin c WHERE c.session_id = OLD.id) THEN
        RAISE EXCEPTION 'Session % already has check-ins and cannot be deleted', OLD.id
            USING ERRCODE = 'P0001', HINT = 'DQ40';
    END IF;
    RETURN OLD;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_session_delete_guard() FROM PUBLIC;

CREATE TRIGGER trg_session_delete_guard
    BEFORE DELETE ON session
    FOR EACH ROW EXECUTE FUNCTION fn_session_delete_guard();

-- ---------------------------------------------------------------------
-- 5. DQ41: decisions and recommendations can be deleted only while the
--    session is 'closed' (the coach prepares the class).
--    - Undo of a decision ("Got it", "Skip", accept, decline) deletes its
--      recommendation_decision row: the recommendation is undecided again.
--    - A changed number of participants present (DQ39) deletes the
--      recommendations of the session (their decisions cascade) before
--      they are calculated again.
--    From 'reviewed' on ("Finish preparation") decisions are final.
--    The session row is locked FOR SHARE: a delete and the move to
--    'reviewed' (which counts undecided recommendations, DQ32) wait for
--    each other, so a session never becomes 'reviewed' with an
--    undecided recommendation.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_recommendation_delete_guard()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
DECLARE
    v_session_id integer;
    v_status     session_status;
BEGIN
    IF TG_TABLE_NAME = 'recommendation' THEN
        v_session_id := OLD.session_id;
    ELSE  -- recommendation_decision
        SELECT r.session_id INTO v_session_id FROM recommendation r WHERE r.id = OLD.recommendation_id;
        IF NOT FOUND THEN
            RETURN OLD;    -- cascade from a recommendation being deleted: checked there
        END IF;
    END IF;

    SELECT s.status INTO v_status FROM session s WHERE s.id = v_session_id FOR SHARE;
    IF NOT FOUND THEN
        RETURN OLD;        -- cascade from a session being deleted: checked by DQ40
    END IF;
    IF v_status <> 'closed' THEN
        RAISE EXCEPTION 'Session % has status %; % can be deleted only while the session is closed',
                        v_session_id, v_status,
                        CASE TG_TABLE_NAME WHEN 'recommendation' THEN 'recommendations' ELSE 'decisions' END
            USING ERRCODE = 'P0001', HINT = 'DQ41';
    END IF;
    RETURN OLD;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_recommendation_delete_guard() FROM PUBLIC;

CREATE TRIGGER trg_recommendation_delete_guard
    BEFORE DELETE ON recommendation
    FOR EACH ROW EXECUTE FUNCTION fn_recommendation_delete_guard();

CREATE TRIGGER trg_decision_delete_guard
    BEFORE DELETE ON recommendation_decision
    FOR EACH ROW EXECUTE FUNCTION fn_recommendation_delete_guard();

-- Undo and recalculation (decided 10 Dec 2026); a decision is still never edited (no UPDATE)
GRANT DELETE ON recommendation, recommendation_decision TO app_write;

-- ---------------------------------------------------------------------
-- 6. DQ42: time of the last password change. The backend rejects login
--    tokens issued before it, so a password change logs out the other
--    sessions of the account (plan step 6). The trigger sets it on every
--    change of password_hash, from the API (Settings) and from the
--    maintenance script (reset) alike; no role writes it directly.
--    Existing accounts start with their creation time.
-- ---------------------------------------------------------------------
ALTER TABLE app_user ADD COLUMN password_changed_at timestamptz;
UPDATE app_user SET password_changed_at = created_at;
ALTER TABLE app_user
    ALTER COLUMN password_changed_at SET DEFAULT now(),
    ALTER COLUMN password_changed_at SET NOT NULL;
COMMENT ON COLUMN app_user.password_changed_at IS
    'Time of the last password change (set by trg_app_user_password_changed); login tokens issued earlier are rejected';

CREATE FUNCTION fn_app_user_password_changed()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = kinetune, pg_temp
AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.password_hash IS DISTINCT FROM OLD.password_hash THEN
        NEW.password_changed_at := now();
    ELSE
        NEW.password_changed_at := OLD.password_changed_at;
    END IF;
    RETURN NEW;
END;
$$;
REVOKE EXECUTE ON FUNCTION fn_app_user_password_changed() FROM PUBLIC;

CREATE TRIGGER trg_app_user_password_changed
    BEFORE INSERT OR UPDATE OF password_hash, password_changed_at ON app_user
    FOR EACH ROW EXECUTE FUNCTION fn_app_user_password_changed();
