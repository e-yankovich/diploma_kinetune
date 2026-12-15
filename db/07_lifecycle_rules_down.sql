-- =====================================================================
-- Kinetune — undo of 07_lifecycle_rules.sql (downgrade of migration 0006)
-- Restores the functions of 02_triggers.sql with the attributes that
-- 04_roles_privileges.sql gave them, and drops the objects 0006 created.
-- =====================================================================

SET search_path TO kinetune;

-- 6. password change time
DROP TRIGGER trg_app_user_password_changed ON app_user;
DROP FUNCTION fn_app_user_password_changed();
ALTER TABLE app_user DROP COLUMN password_changed_at;

-- 5. decisions and recommendations are final again
REVOKE DELETE ON recommendation, recommendation_decision FROM app_write;
DROP TRIGGER trg_decision_delete_guard ON recommendation_decision;
DROP TRIGGER trg_recommendation_delete_guard ON recommendation;
DROP FUNCTION fn_recommendation_delete_guard();

-- 4. session delete guard
DROP TRIGGER trg_session_delete_guard ON session;
DROP FUNCTION fn_session_delete_guard();

-- 3. session edit guard and the plan_id grant
REVOKE UPDATE (plan_id) ON session FROM app_write;
DROP TRIGGER trg_session_edit_guard ON session;
DROP FUNCTION fn_session_edit_guard();

-- 2. closing a check-in no longer checks the plan
DROP TRIGGER trg_session_close_plan_reviewed ON session;
DROP FUNCTION fn_session_close_plan_reviewed();

-- 1. plan lock as before: any session locks its plan
CREATE OR REPLACE FUNCTION plan_is_locked(p_plan_id integer)
RETURNS boolean
LANGUAGE sql STABLE
SET search_path = kinetune, pg_temp
RETURN EXISTS (SELECT 1 FROM session s WHERE s.plan_id = p_plan_id);

COMMENT ON FUNCTION plan_is_locked(integer) IS
    'true when any session uses the plan: its items and fields can no longer change';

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
        RAISE EXCEPTION 'Plan % is used by a session and cannot be changed; duplicate it instead', OLD.id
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
            RAISE EXCEPTION 'Plan % is used by a session and cannot be changed; duplicate it instead', v_plan_id
                USING ERRCODE = 'P0001', HINT = 'DQ31';
        END IF;
        IF v_status <> 'draft' THEN
            UPDATE plan SET status = 'draft' WHERE id = v_plan_id;
        END IF;
    END LOOP;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END;
$$;
