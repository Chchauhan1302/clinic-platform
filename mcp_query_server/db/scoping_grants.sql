-- ============================================================================
-- File 2 — scoping option A (per-doctor views) extra grants.
--
-- Prerequisite: File 1's backend/db/readonly_setup.sql has already run. It created
-- the v_staff / v_patients / v_assessments views and the clinic_readonly user with
-- SELECT on those VIEWS ONLY (no base-table access).
--
-- This file adds JUST enough privilege for the MCP service to build per-doctor views
-- (v_patients_<id> / v_assessments_<id>) AT QUERY TIME, while preserving the hard
-- guarantee that clinic_readonly can never read base tables:
--
--   * CREATE VIEW lets it create the per-doctor views.
--   * SHOW VIEW lets it reference the v_* views in those new views' definitions.
--   * It still has NO SELECT on any base table. CREATE VIEW does NOT bypass the SELECT
--     requirement on referenced objects, so clinic_readonly can only ever build views
--     over the v_* surface it can already read — which excludes users.password_hash and
--     the leads table entirely. (Verify: SELECT on `leads` / base `users` still -> 1142.)
--
-- DROP is deliberately NOT granted: ensure_doctor_views() uses plain CREATE VIEW and
-- ignores "already exists" (errno 1050), so it never needs to replace/drop anything.
--
-- Idempotent. Apply as root, AFTER readonly_setup.sql:
--   docker compose exec -T mysql mysql -uroot -prootpass clinicdb < mcp_query_server/db/scoping_grants.sql
-- ============================================================================

-- CREATE VIEW must be database-wide because the per-doctor view names are dynamic.
GRANT CREATE VIEW ON clinicdb.* TO 'clinic_readonly'@'%';

-- SHOW VIEW only on the three shared read-only views the per-doctor views are built on.
GRANT SHOW VIEW, SELECT ON clinicdb.v_patients    TO 'clinic_readonly'@'%';
GRANT SHOW VIEW, SELECT ON clinicdb.v_assessments TO 'clinic_readonly'@'%';
GRANT SHOW VIEW, SELECT ON clinicdb.v_staff       TO 'clinic_readonly'@'%';

FLUSH PRIVILEGES;
