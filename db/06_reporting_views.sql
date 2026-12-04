-- =====================================================================
-- Kinetune — reporting views: check-in summary, KPIs, masked accounts
-- Applied by Alembic migration 0005. Manual run:
--   psql -v ON_ERROR_STOP=1 --single-transaction -f 06_reporting_views.sql
--
-- All views calculate on read (no stored copies, 3NF). Privileges follow
-- the checklist in docs/database/security_and_access.md §3.3: SELECT on
-- every view granted to app_read explicitly (app_write and app_admin
-- inherit it); the function is not executable by PUBLIC and has a fixed
-- search_path. They are plain views, not materialized: the data is small (one
-- coach, a few hundred sessions a year), so they answer in milliseconds
-- and always show current numbers without a refresh job.
-- =====================================================================

SET search_path TO kinetune;

-- ---------------------------------------------------------------------
-- 1. Check-in summary (US3.4): aggregated counts only, never single
--    check-ins. Counting rules (thesis 2.5, business rules v2): each factor
--    separately; the base is the number of participants present, but the
--    number of check-ins when it is higher or when the number present is
--    not entered yet (the coach then sees a warning).
-- ---------------------------------------------------------------------
CREATE VIEW v_checkin_summary AS
WITH counts AS (
    SELECT s.id AS session_id,
           count(c.id)                                 AS checkin_count,
           count(c.id) FILTER (WHERE c.energy = 'low') AS low_energy_count,
           count(c.id) FILTER (WHERE c.poor_sleep)     AS poor_sleep_count
      FROM session s
      LEFT JOIN checkin c ON c.session_id = s.id
     GROUP BY s.id
)
SELECT s.id                   AS session_id,
       s.status,
       s.participants_present,
       k.checkin_count,
       -- GREATEST ignores NULL: no number present yet -> the check-ins
       GREATEST(s.participants_present, k.checkin_count)::integer AS base_count,
       coalesce(k.checkin_count > s.participants_present, false)  AS checkins_exceed_present,
       k.low_energy_count,
       k.poor_sleep_count
  FROM session s
  JOIN counts k ON k.session_id = s.id;

-- discomfort per body part of the check-in form; zero counts are listed too,
-- so the coach sees every body part of the form for every session
CREATE VIEW v_checkin_discomfort AS
SELECT s.id        AS session_id,
       b.id        AS body_area_id,
       b.code      AS body_area_code,
       b.name_en   AS body_area_name,
       count(d.checkin_id) AS discomfort_count
  FROM session s
 CROSS JOIN body_area b
  LEFT JOIN checkin c            ON c.session_id = s.id
  LEFT JOIN checkin_discomfort d ON d.checkin_id = c.id AND d.body_area_id = b.id
 WHERE b.is_in_checkin
 GROUP BY s.id, b.id, b.code, b.name_en;

-- ---------------------------------------------------------------------
-- 2. KPIs (thesis Table 2.2, data_dictionary.md §8). K1 (plan preparation
--    time) is recorded by the author and not stored. Only sessions whose
--    check-in is closed: before that the number present is unknown.
--    Shares are between 0 and 1, rounded to 3 decimals; NULL when the base
--    is 0. Targets (kept in the documentation, not in the data):
--    K2 >= 0.50, K3 >= 0.60 (absolute numbers below 10 decisions), K4 >= 0.15.
-- ---------------------------------------------------------------------
CREATE VIEW v_session_kpi AS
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

-- the same KPIs over all closed sessions of a coach (e.g. the pilot):
-- sums first, then the share, so a small class does not weigh as much as a large one
CREATE VIEW v_coach_kpi AS
SELECT coach_id,
       count(*)                AS session_count,
       sum(base_count)         AS base_total,
       sum(checkin_count)      AS checkin_total,
       round(sum(checkin_count)::numeric  / nullif(sum(base_count), 0), 3)    AS k2_checkin_share,
       sum(decided_count)      AS decided_total,
       sum(accepted_count)     AS accepted_total,
       round(sum(accepted_count)::numeric / nullif(sum(decided_count), 0), 3) AS k3_accept_share,
       sum(feedback_count)     AS feedback_total,
       round(sum(feedback_count)::numeric / nullif(sum(base_count), 0), 3)    AS k4_feedback_share,
       min(starts_at)          AS first_session_at,
       max(starts_at)          AS last_session_at
  FROM v_session_kpi
 GROUP BY coach_id;

-- ---------------------------------------------------------------------
-- 3. Masked accounts. The only personal data is the e-mail of an account
--    (check-ins and feedback are anonymous by design). app_read cannot
--    read app_user.email (column privileges, 04_roles_privileges.sql); this
--    view shows it masked, so reports can still tell accounts apart.
-- ---------------------------------------------------------------------
CREATE FUNCTION mask_email(p_email text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
AS $$
    -- first character of the local part, '***', then the domain:
    -- 'coach@example.com' -> 'c***@example.com'
    SELECT left(split_part(p_email, '@', 1), 1) || '***@' || split_part(p_email, '@', 2)
$$;

-- security_barrier: a function in the caller's WHERE clause cannot be run
-- before the masking and so cannot see the real e-mail
CREATE VIEW v_app_user_masked WITH (security_barrier) AS
SELECT u.id,
       mask_email(u.email) AS email_masked,
       u.display_name,
       u.is_active,
       u.created_at,
       u.last_login_at,
       coalesce(array_agg(r.code ORDER BY r.code) FILTER (WHERE r.code IS NOT NULL), '{}') AS roles
  FROM app_user u
  LEFT JOIN user_role ur ON ur.user_id = u.id
  LEFT JOIN role r       ON r.id = ur.role_id
 GROUP BY u.id;

-- ---------------------------------------------------------------------
-- Privileges
-- ---------------------------------------------------------------------
-- A function is executable by PUBLIC when it is created, and the
-- schema-level default privileges cannot take that away, so it is revoked
-- here. The view calls the function with the caller's rights: the
-- reporting roles get EXECUTE explicitly.
ALTER FUNCTION mask_email(text) SET search_path = kinetune, pg_temp;
REVOKE EXECUTE ON FUNCTION mask_email(text) FROM PUBLIC;
GRANT  EXECUTE ON FUNCTION mask_email(text) TO app_read;

GRANT SELECT ON v_checkin_summary, v_checkin_discomfort, v_session_kpi, v_coach_kpi,
                v_app_user_masked TO app_read;

-- ---------------------------------------------------------------------
-- Comments
-- ---------------------------------------------------------------------
COMMENT ON VIEW v_checkin_summary IS
    'Per session: check-ins, base (participants present, or check-ins if higher or not entered), low energy and poor sleep counts; aggregated only (US3.4)';
COMMENT ON VIEW v_checkin_discomfort IS
    'Per session and body part of the check-in form: number of participants with discomfort (zero rows included)';
COMMENT ON VIEW v_session_kpi IS
    'KPIs per closed session: K2 check-in share, K3 accepted share of decided recommendations, K4 feedback share (thesis Table 2.2)';
COMMENT ON VIEW v_coach_kpi IS
    'KPIs over all closed sessions of a coach, computed from sums (pilot evaluation)';
COMMENT ON FUNCTION mask_email(text) IS
    'Masks an e-mail address: first character of the local part, ***, domain';
COMMENT ON VIEW v_app_user_masked IS
    'Accounts with the e-mail masked and the role codes; personal data for reports without the real address (security_barrier)';
