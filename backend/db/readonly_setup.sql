-- ============================================================================
-- Read-only query surface for the File 2 NL->SQL MCP server.
--
-- File 2 executes generated SQL, so the real guardrail is the database itself:
--   * It connects as `clinic_readonly`, which has SELECT on the VIEWS below ONLY.
--   * It has NO privileges on the base tables, so it physically cannot read
--     `users.password_hash` or the `leads` table (un-onboarded public PII).
--   * The views are SQL SECURITY DEFINER (the default), so they run with the
--     creator's rights — the readonly user reads them without base-table grants.
--
-- Idempotent: safe to re-run. Apply as root:
--   docker compose exec -T mysql mysql -uroot -prootpass clinicdb < db/readonly_setup.sql
-- ============================================================================

-- Staff: id / name / role only — never password_hash.
CREATE OR REPLACE VIEW v_staff AS
SELECT id, full_name, email, role, is_active, created_at
FROM users;

-- Patients: operational + assignment fields (used for scoping in File 2).
-- Includes the manual monitoring flag so File 2 can answer "who is under monitoring".
CREATE OR REPLACE VIEW v_patients AS
SELECT id, full_name, age, sex, phone, email, room_number,
       admission_status, admitted_at, discharged_at,
       assigned_doctor_id, is_monitored, monitored_reason, monitored_at,
       notes, created_at, updated_at
FROM patients;

-- Assessments: the verdict columns + which cardiac fields were estimated. The raw
-- JSON blobs (inputs / probabilities / recommended_tests) are intentionally omitted.
CREATE OR REPLACE VIEW v_assessments AS
SELECT id, patient_id, predicted_class, risk_level, disease_name,
       confidence, estimated_fields, created_by, created_at
FROM assessments;

-- Least-privilege read-only account for File 2.
-- NOTE: change the password before any non-local deployment.
CREATE USER IF NOT EXISTS 'clinic_readonly'@'%' IDENTIFIED BY 'readonly_pass';

-- Grant SELECT on the VIEWS only — no base-table access whatsoever.
GRANT SELECT ON clinicdb.v_staff       TO 'clinic_readonly'@'%';
GRANT SELECT ON clinicdb.v_patients    TO 'clinic_readonly'@'%';
GRANT SELECT ON clinicdb.v_assessments TO 'clinic_readonly'@'%';

FLUSH PRIVILEGES;
