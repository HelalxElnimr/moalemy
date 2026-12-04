-- Moalemy | مُعلّمي  -  PostgreSQL 15+ reference schema (Phase 1 design)
-- Django models/migrations in Phase 2 must reproduce these tables, constraints and indexes.
-- Conventions
--   * Every tenant-owned table has tenant_id and composite FKs (tenant_id, x_id) so a row can never point at another tenant's row.
--   * Money = bigint piasters (EGP * 100). No float anywhere.
--   * Financial and attendance history is never hard-deleted; corrections are new rows.
--   * Times are timestamptz (UTC). Class dates/times are also stored in the tenant timezone (default Africa/Cairo).
--   * Phones are E.164 (+20...), normalised from Egyptian input (010/011/012/015).

DO $$ BEGIN CREATE EXTENSION IF NOT EXISTS pg_trgm; EXCEPTION WHEN others THEN RAISE NOTICE 'pg_trgm unavailable, using btree for student search'; END $$;

-- ---------- enums ----------
CREATE TYPE tenant_role        AS ENUM ('teacher','secretary');
CREATE TYPE platform_role      AS ENUM ('admin','super_admin');
CREATE TYPE record_status      AS ENUM ('active','archived');
CREATE TYPE session_status     AS ENUM ('scheduled','in_progress','attendance_closed','cancelled','rescheduled');
CREATE TYPE attendance_status  AS ENUM ('present','absent');
CREATE TYPE attendance_source  AS ENUM ('qr','manual');
CREATE TYPE followup_status    AS ENUM ('not_followed','informed','no_answer','phone_unavailable','will_call_later','excused');
CREATE TYPE contact_method     AS ENUM ('call','whatsapp','other');
CREATE TYPE payment_method     AS ENUM ('cash','transfer','other');
CREATE TYPE charge_kind        AS ENUM ('monthly_fee','other');
CREATE TYPE adjustment_kind    AS ENUM ('reversal','discount','correction','write_off');
CREATE TYPE delivery_status    AS ENUM ('not_delivered','delivered');
CREATE TYPE result_status      AS ENUM ('scored','absent_from_exam');
CREATE TYPE parent_link_status AS ENUM ('pending','verified','revoked');

-- ---------- identity ----------
CREATE TABLE users (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  phone_e164    text NOT NULL UNIQUE CHECK (phone_e164 ~ '^\+20(10|11|12|15)[0-9]{8}$'),
  full_name     text NOT NULL,
  password_hash text NOT NULL,                    -- Argon2id
  is_active     boolean NOT NULL DEFAULT true,
  phone_verified_at timestamptz,
  failed_logins int NOT NULL DEFAULT 0,
  locked_until  timestamptz,
  totp_secret_enc bytea,                          -- required for admin/super_admin
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE platform_role_assignments (          -- admin / super_admin only, created by super_admin
  user_id   uuid NOT NULL REFERENCES users(id),
  role      platform_role NOT NULL,
  granted_by uuid NOT NULL REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, role)
);

CREATE TABLE tenants (                            -- one per teacher workspace
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name        text NOT NULL,
  owner_user_id uuid NOT NULL REFERENCES users(id),
  timezone    text NOT NULL DEFAULT 'Africa/Cairo',
  currency    char(3) NOT NULL DEFAULT 'EGP',
  status      record_status NOT NULL DEFAULT 'active',
  student_code_seq bigint NOT NULL DEFAULT 1000,  -- locked FOR UPDATE when issuing codes
  receipt_seq      bigint NOT NULL DEFAULT 0,
  settings    jsonb NOT NULL DEFAULT '{}',
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE tenant_memberships (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id  uuid NOT NULL REFERENCES tenants(id),
  user_id    uuid NOT NULL REFERENCES users(id),
  role       tenant_role NOT NULL,
  is_active  boolean NOT NULL DEFAULT true,
  invited_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, user_id),
  UNIQUE (tenant_id, id)
);
CREATE UNIQUE INDEX one_teacher_per_tenant ON tenant_memberships(tenant_id) WHERE role='teacher';

CREATE TABLE secretary_permissions (              -- explicit grants; default set is the "base" list in the access matrix
  membership_id uuid NOT NULL REFERENCES tenant_memberships(id) ON DELETE CASCADE,
  permission    text NOT NULL CHECK (permission IN (
    'groups.create','students.edit','prices.edit','discounts.apply','grades.view','reports.view','attendance.correct')),
  PRIMARY KEY (membership_id, permission)
);

CREATE TABLE invitations (                        -- secretary invites, parent link codes, recovery codes (all one-time, hashed)
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id  uuid REFERENCES tenants(id),         -- NULL only for admin-issued recovery codes
  kind       text NOT NULL CHECK (kind IN ('secretary','parent','recovery')),
  invitee_name text,
  phone_e164 text NOT NULL CHECK (phone_e164 ~ '^\+20(10|11|12|15)[0-9]{8}$'),
  student_id uuid,                                -- for parent invites
  permissions text[] NOT NULL DEFAULT '{}',       -- secretary invites: grants applied on accept
  token_hash bytea NOT NULL UNIQUE,               -- sha256 of one-time token
  expires_at timestamptz NOT NULL,
  used_at    timestamptz,
  created_by uuid NOT NULL REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE auth_sessions (                      -- server-side sessions (HttpOnly cookie holds only the opaque id)
  id_hash     bytea PRIMARY KEY,
  user_id     uuid NOT NULL REFERENCES users(id),
  active_context jsonb,                           -- {"role":"secretary","tenant_id":"..."}
  remember    boolean NOT NULL DEFAULT false,
  ip          inet, user_agent text,
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL,
  revoked_at  timestamptz
);
CREATE INDEX ON auth_sessions(user_id) WHERE revoked_at IS NULL;

-- ---------- academic ----------
CREATE TABLE subjects (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL, status record_status NOT NULL DEFAULT 'active',
  UNIQUE (tenant_id, id), UNIQUE (tenant_id, name)
);

CREATE TABLE groups (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  name text NOT NULL,
  subject_id uuid,
  stage text NOT NULL,                            -- المرحلة
  grade_level text NOT NULL,                      -- الصف
  location text,
  monthly_fee_piasters bigint NOT NULL DEFAULT 0 CHECK (monthly_fee_piasters >= 0),
  status record_status NOT NULL DEFAULT 'active',
  created_by uuid NOT NULL REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, id),
  FOREIGN KEY (tenant_id, subject_id) REFERENCES subjects(tenant_id, id)
);

CREATE TABLE group_schedules (                    -- weekly pattern
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL,
  group_id uuid NOT NULL,
  weekday smallint NOT NULL CHECK (weekday BETWEEN 0 AND 6),  -- 0 = Saturday
  start_time time NOT NULL, end_time time NOT NULL CHECK (end_time > start_time),
  valid_from date NOT NULL DEFAULT current_date, valid_to date,
  FOREIGN KEY (tenant_id, group_id) REFERENCES groups(tenant_id, id),
  UNIQUE (tenant_id, id)
);

CREATE TABLE students (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  code text NOT NULL,                             -- ST-1001, unique within tenant
  full_name text NOT NULL,
  student_phone_e164 text,
  parent_phone_e164 text NOT NULL,
  stage text, grade_level text,
  joined_on date NOT NULL DEFAULT current_date,
  status record_status NOT NULL DEFAULT 'active',
  photo_key text,                                 -- object storage key, optional
  teacher_notes text,
  archived_at timestamptz, archived_by uuid REFERENCES users(id),
  created_by uuid NOT NULL REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, id), UNIQUE (tenant_id, code)
);
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_extension WHERE extname='pg_trgm') THEN
    EXECUTE 'CREATE INDEX students_search ON students USING gin (full_name gin_trgm_ops)';
  ELSE EXECUTE 'CREATE INDEX students_search ON students (full_name)'; END IF;
END $$;
CREATE INDEX students_parent_phone ON students(tenant_id, parent_phone_e164);

CREATE TABLE student_qr_credentials (             -- QR carries only an opaque token, never PII
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, student_id uuid NOT NULL,
  token_hash bytea NOT NULL UNIQUE,               -- sha256(token); token = 128-bit random, shown once in QR
  token_prefix char(6) NOT NULL,                  -- for support lookup only
  issued_at timestamptz NOT NULL DEFAULT now(), revoked_at timestamptz,
  FOREIGN KEY (tenant_id, student_id) REFERENCES students(tenant_id, id)
);
CREATE UNIQUE INDEX one_active_qr ON student_qr_credentials(student_id) WHERE revoked_at IS NULL;

CREATE TABLE parent_student_links (               -- cross-tenant by design; one parent user, many children
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  parent_user_id uuid NOT NULL REFERENCES users(id),
  tenant_id uuid NOT NULL, student_id uuid NOT NULL,
  relationship text NOT NULL DEFAULT 'parent',
  status parent_link_status NOT NULL DEFAULT 'pending',
  verified_by_invitation uuid REFERENCES invitations(id), verified_at timestamptz,
  FOREIGN KEY (tenant_id, student_id) REFERENCES students(tenant_id, id),
  UNIQUE (parent_user_id, student_id)
);
CREATE INDEX ON parent_student_links(parent_user_id) WHERE status='verified';

CREATE TABLE group_enrollments (                  -- history: who was in which group when
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, group_id uuid NOT NULL, student_id uuid NOT NULL,
  starts_on date NOT NULL DEFAULT current_date, ends_on date CHECK (ends_on IS NULL OR ends_on >= starts_on),
  monthly_fee_override_piasters bigint CHECK (monthly_fee_override_piasters >= 0),
  FOREIGN KEY (tenant_id, group_id) REFERENCES groups(tenant_id, id),
  FOREIGN KEY (tenant_id, student_id) REFERENCES students(tenant_id, id),
  UNIQUE (tenant_id, id)
);
CREATE UNIQUE INDEX one_open_enrollment ON group_enrollments(group_id, student_id) WHERE ends_on IS NULL;

CREATE TABLE class_sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, group_id uuid NOT NULL,
  schedule_id uuid,
  session_date date NOT NULL, starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL CHECK (ends_at > starts_at),
  status session_status NOT NULL DEFAULT 'scheduled',
  is_makeup boolean NOT NULL DEFAULT false,
  rescheduled_to uuid REFERENCES class_sessions(id),
  cancel_reason text,
  attendance_opened_by uuid REFERENCES users(id), attendance_opened_at timestamptz,
  attendance_closed_by uuid REFERENCES users(id), attendance_closed_at timestamptz,
  present_count int, absent_count int,            -- frozen at close
  FOREIGN KEY (tenant_id, group_id) REFERENCES groups(tenant_id, id),
  FOREIGN KEY (tenant_id, schedule_id) REFERENCES group_schedules(tenant_id, id),
  UNIQUE (tenant_id, id)
);
CREATE UNIQUE INDEX one_session_per_slot ON class_sessions(group_id, starts_at) WHERE status <> 'cancelled';

-- ---------- attendance ----------
CREATE TABLE attendance_records (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, session_id uuid NOT NULL, student_id uuid NOT NULL,
  status attendance_status NOT NULL,
  source attendance_source NOT NULL,
  marked_by uuid NOT NULL REFERENCES users(id),
  marked_at timestamptz NOT NULL DEFAULT now(),
  manual_reason text CHECK (source <> 'manual' OR manual_reason IS NOT NULL),
  FOREIGN KEY (tenant_id, session_id) REFERENCES class_sessions(tenant_id, id),
  FOREIGN KEY (tenant_id, student_id) REFERENCES students(tenant_id, id),
  UNIQUE (tenant_id, id),
  CONSTRAINT one_record_per_student_per_session UNIQUE (session_id, student_id)   -- the DB-level duplicate guard
);
CREATE INDEX ON attendance_records(tenant_id, student_id, marked_at DESC);

CREATE TABLE attendance_corrections (             -- append-only
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, attendance_id uuid NOT NULL,
  old_status attendance_status NOT NULL, new_status attendance_status NOT NULL,
  reason text NOT NULL CHECK (length(reason) >= 3),
  corrected_by uuid NOT NULL REFERENCES users(id), corrected_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, attendance_id) REFERENCES attendance_records(tenant_id, id)
);

CREATE TABLE absence_follow_ups (                 -- one row per attempt
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, session_id uuid NOT NULL, student_id uuid NOT NULL,
  method contact_method NOT NULL, outcome followup_status NOT NULL,
  note text, attempted_by uuid NOT NULL REFERENCES users(id), attempted_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, session_id) REFERENCES class_sessions(tenant_id, id),
  FOREIGN KEY (tenant_id, student_id) REFERENCES students(tenant_id, id)
);
CREATE INDEX ON absence_follow_ups(tenant_id, session_id, student_id, attempted_at DESC);

-- ---------- finance (all amounts in piasters) ----------
CREATE TABLE student_charges (                    -- what is owed; generated per month per enrollment
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, student_id uuid NOT NULL, group_id uuid,
  kind charge_kind NOT NULL DEFAULT 'monthly_fee',
  period_month date NOT NULL CHECK (period_month = date_trunc('month', period_month)::date),
  amount_piasters bigint NOT NULL CHECK (amount_piasters >= 0),
  created_by uuid REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, student_id) REFERENCES students(tenant_id, id),
  FOREIGN KEY (tenant_id, group_id) REFERENCES groups(tenant_id, id),
  UNIQUE (tenant_id, id)
);
CREATE UNIQUE INDEX one_monthly_charge ON student_charges(student_id, group_id, period_month) WHERE kind='monthly_fee';

CREATE TABLE payment_transactions (               -- immutable
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, student_id uuid NOT NULL,
  amount_piasters bigint NOT NULL CHECK (amount_piasters > 0),
  method payment_method NOT NULL,
  received_at timestamptz NOT NULL DEFAULT now(),
  received_by uuid NOT NULL REFERENCES users(id),
  idempotency_key uuid NOT NULL,                  -- client-generated per submit
  note text,
  FOREIGN KEY (tenant_id, student_id) REFERENCES students(tenant_id, id),
  UNIQUE (tenant_id, id), UNIQUE (tenant_id, idempotency_key)
);

CREATE TABLE payment_allocations (                -- a payment can cover several charges or booklet orders
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, payment_id uuid NOT NULL,
  charge_id uuid, booklet_order_id uuid,
  amount_piasters bigint NOT NULL CHECK (amount_piasters > 0),
  CHECK ((charge_id IS NOT NULL)::int + (booklet_order_id IS NOT NULL)::int = 1),
  FOREIGN KEY (tenant_id, payment_id) REFERENCES payment_transactions(tenant_id, id),
  FOREIGN KEY (tenant_id, charge_id) REFERENCES student_charges(tenant_id, id)
);

CREATE TABLE receipts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, payment_id uuid NOT NULL,
  receipt_no bigint NOT NULL,                     -- from tenants.receipt_seq under row lock, gap-free per tenant
  issued_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, payment_id) REFERENCES payment_transactions(tenant_id, id),
  UNIQUE (tenant_id, receipt_no), UNIQUE (payment_id)
);

CREATE TABLE financial_adjustments (              -- teacher-only; reversals reference the original, never edit it
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, kind adjustment_kind NOT NULL,
  payment_id uuid, charge_id uuid,
  amount_piasters bigint NOT NULL CHECK (amount_piasters <> 0),
  reason text NOT NULL CHECK (length(reason) >= 3),
  created_by uuid NOT NULL REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (payment_id IS NOT NULL OR charge_id IS NOT NULL),
  FOREIGN KEY (tenant_id, payment_id) REFERENCES payment_transactions(tenant_id, id),
  FOREIGN KEY (tenant_id, charge_id) REFERENCES student_charges(tenant_id, id)
);

-- ---------- booklets (payment and delivery are separate) ----------
CREATE TABLE booklets (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, title text NOT NULL, subject_id uuid, grade_level text, group_id uuid,
  price_piasters bigint NOT NULL CHECK (price_piasters >= 0),
  stock_tracked boolean NOT NULL DEFAULT false, stock_qty int CHECK (stock_qty IS NULL OR stock_qty >= 0),
  status record_status NOT NULL DEFAULT 'active',
  FOREIGN KEY (tenant_id, subject_id) REFERENCES subjects(tenant_id, id),
  FOREIGN KEY (tenant_id, group_id) REFERENCES groups(tenant_id, id),
  UNIQUE (tenant_id, id)
);
CREATE TABLE student_booklet_orders (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, booklet_id uuid NOT NULL, student_id uuid NOT NULL,
  price_piasters bigint NOT NULL CHECK (price_piasters >= 0),   -- price snapshot
  created_by uuid NOT NULL REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, booklet_id) REFERENCES booklets(tenant_id, id),
  FOREIGN KEY (tenant_id, student_id) REFERENCES students(tenant_id, id),
  UNIQUE (tenant_id, id), UNIQUE (booklet_id, student_id)
);
ALTER TABLE payment_allocations ADD FOREIGN KEY (tenant_id, booklet_order_id) REFERENCES student_booklet_orders(tenant_id, id);
CREATE TABLE booklet_deliveries (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, order_id uuid NOT NULL,
  status delivery_status NOT NULL, delivered_at timestamptz, delivered_by uuid REFERENCES users(id),
  FOREIGN KEY (tenant_id, order_id) REFERENCES student_booklet_orders(tenant_id, id),
  UNIQUE (order_id)
);

-- ---------- exams ----------
CREATE TABLE exams (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, group_id uuid NOT NULL, subject_id uuid,
  title text NOT NULL, exam_date date NOT NULL,
  max_score numeric(6,2) NOT NULL CHECK (max_score > 0),
  pass_score numeric(6,2) CHECK (pass_score IS NULL OR pass_score <= max_score),
  description text,
  show_rank boolean NOT NULL DEFAULT false,                          -- parents see rank only if the teacher chose so
  published_at timestamptz, published_by uuid REFERENCES users(id),   -- parents see results only after this
  created_by uuid NOT NULL REFERENCES users(id),
  FOREIGN KEY (tenant_id, group_id) REFERENCES groups(tenant_id, id),
  UNIQUE (tenant_id, id)
);
CREATE TABLE exam_results (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, exam_id uuid NOT NULL, student_id uuid NOT NULL,
  status result_status NOT NULL DEFAULT 'scored',
  score numeric(6,2) CHECK (score >= 0),
  CHECK ((status='scored' AND score IS NOT NULL) OR (status='absent_from_exam' AND score IS NULL)),
  entered_by uuid NOT NULL REFERENCES users(id), updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, exam_id) REFERENCES exams(tenant_id, id),
  FOREIGN KEY (tenant_id, student_id) REFERENCES students(tenant_id, id),
  UNIQUE (tenant_id, id), UNIQUE (exam_id, student_id)
  -- score <= exams.max_score enforced by trigger exam_results_check_max()
);
CREATE TABLE exam_result_history (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL, result_id uuid NOT NULL,
  old_status result_status, old_score numeric(6,2), new_status result_status NOT NULL, new_score numeric(6,2),
  changed_by uuid NOT NULL REFERENCES users(id), changed_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, result_id) REFERENCES exam_results(tenant_id, id)
);

-- ---------- administration ----------
CREATE TABLE audit_logs (                         -- append-only; app role has INSERT only
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at timestamptz NOT NULL DEFAULT now(),
  actor_user_id uuid, actor_role text, tenant_id uuid,
  action text NOT NULL,                           -- e.g. payment.create, attendance.correct, admin.support_access
  entity_type text NOT NULL, entity_id text,
  before jsonb, after jsonb,                      -- PII-minimised
  ip inet, request_id text
);
CREATE INDEX ON audit_logs(tenant_id, at DESC);
CREATE INDEX ON audit_logs(actor_user_id, at DESC);

CREATE TABLE support_requests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid REFERENCES tenants(id), requester_user_id uuid NOT NULL REFERENCES users(id),
  subject text NOT NULL, body text NOT NULL, status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','in_progress','closed')),
  assigned_admin uuid REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE support_access_grants (              -- admin sees tenant data only through an explicit, time-limited, logged grant
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id), admin_user_id uuid NOT NULL REFERENCES users(id),
  support_request_id uuid NOT NULL REFERENCES support_requests(id),
  scope text NOT NULL CHECK (scope IN ('read_students','read_attendance','read_finance')),
  granted_by uuid NOT NULL REFERENCES users(id),  -- the teacher (consent) or super_admin (policy)
  expires_at timestamptz NOT NULL, revoked_at timestamptz, reason text,
  CHECK (expires_at <= created_at + interval '73 hours'), created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE notifications (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id), tenant_id uuid,
  kind text NOT NULL, title text NOT NULL, body text, read_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE admin_permissions (                  -- what a regular admin may do; super_admin implicitly has all. Least privilege.
  user_id uuid NOT NULL REFERENCES users(id), permission text NOT NULL CHECK (permission IN ('users.manage','teachers.create','support.handle','audit.view','stats.view')),
  granted_by uuid NOT NULL REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (user_id, permission)
);
CREATE TABLE platform_settings (key text PRIMARY KEY, value jsonb NOT NULL, updated_by uuid REFERENCES users(id), updated_at timestamptz NOT NULL DEFAULT now());

-- ---------- defence in depth: row level security ----------
-- The app sets, per transaction: SET LOCAL app.tenant_id = '<uuid>'; SET LOCAL app.user_id = '<uuid>'.
-- Table owner role migrates; the app connects as moalemy_app (no BYPASSRLS).
-- Example policy, repeated for every table carrying tenant_id:
ALTER TABLE students ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON students
  USING (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);
-- Parent read policy: rows reachable through a verified link, regardless of tenant context.
CREATE POLICY parent_linked_read ON students FOR SELECT
  USING (EXISTS (SELECT 1 FROM parent_student_links l
                 WHERE l.student_id = students.id AND l.status='verified'
                   AND l.parent_user_id = nullif(current_setting('app.user_id', true), '')::uuid));

-- Append-only guards
CREATE OR REPLACE FUNCTION forbid_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% on % is not allowed (append-only)', TG_OP, TG_TABLE_NAME; END $$;
CREATE TRIGGER audit_logs_append_only BEFORE UPDATE OR DELETE ON audit_logs FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER payments_append_only BEFORE UPDATE OR DELETE ON payment_transactions FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER allocations_append_only BEFORE UPDATE OR DELETE ON payment_allocations FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER receipts_append_only BEFORE UPDATE OR DELETE ON receipts FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER adjustments_append_only BEFORE UPDATE OR DELETE ON financial_adjustments FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER corrections_append_only BEFORE UPDATE OR DELETE ON attendance_corrections FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

CREATE OR REPLACE FUNCTION exam_results_check_max() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE m numeric;
BEGIN
  SELECT max_score INTO m FROM exams WHERE id = NEW.exam_id;
  IF NEW.score IS NOT NULL AND NEW.score > m THEN RAISE EXCEPTION 'score % exceeds max %', NEW.score, m; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER exam_results_max BEFORE INSERT OR UPDATE ON exam_results FOR EACH ROW EXECUTE FUNCTION exam_results_check_max();

CREATE TRIGGER exam_history_append_only BEFORE UPDATE OR DELETE ON exam_result_history FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

-- one reversal per payment (a payment cannot be reversed twice)
CREATE UNIQUE INDEX one_reversal_per_payment ON financial_adjustments(payment_id) WHERE kind='reversal';

-- ============================================================================================
-- Row level security on every table that holds tenant business data (Phase 8).
-- Runtime: the app role (moalemy_app) is NOT the owner and has no BYPASSRLS. Every request runs
-- `SET LOCAL ROLE moalemy_app` + sets app.tenant_id / app.user_id (see core/auth.py), so a query
-- that forgets its tenant filter still returns nothing from another tenant.
-- Identity tables read before a tenant is chosen (users, auth_sessions, tenant_memberships, invitations,
-- parent_student_links, secretary_permissions, tenants, platform_*, support_*, notifications) are
-- NOT under RLS: they are protected by application checks and tests, documented in PHASE8.md.
-- ============================================================================================
CREATE OR REPLACE FUNCTION app_tenant() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.tenant_id', true), '')::uuid $$;
CREATE OR REPLACE FUNCTION app_user() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$;
CREATE OR REPLACE FUNCTION is_platform_admin() RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = __SCHEMA__ AS $$
  SELECT EXISTS (SELECT 1 FROM platform_role_assignments WHERE user_id = nullif(current_setting('app.user_id', true), '')::uuid) $$;

DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['subjects','groups','group_schedules','student_qr_credentials','group_enrollments','class_sessions','attendance_records','attendance_corrections',
    'absence_follow_ups','student_charges','payment_transactions','payment_allocations','receipts','financial_adjustments','booklets','student_booklet_orders','booklet_deliveries',
    'exams','exam_results','exam_result_history'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (tenant_id = app_tenant()) WITH CHECK (tenant_id = app_tenant())', t);
  END LOOP;
END $$;

-- audit log: anyone may append; reads only inside the own tenant, or by a platform admin (the app further limits which actions an admin may list)
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
CREATE POLICY audit_insert ON audit_logs FOR INSERT WITH CHECK (true);
CREATE POLICY audit_read ON audit_logs FOR SELECT USING (tenant_id = app_tenant() OR is_platform_admin());

-- Admins see COUNTS only. These SECURITY DEFINER functions are the only door through RLS for platform statistics.
CREATE OR REPLACE FUNCTION platform_counts() RETURNS TABLE(students bigint) LANGUAGE sql STABLE SECURITY DEFINER SET search_path = __SCHEMA__ AS $$ SELECT count(*) FROM students $$;
CREATE OR REPLACE FUNCTION tenant_counts() RETURNS TABLE(tenant_id uuid, students_count bigint) LANGUAGE sql STABLE SECURITY DEFINER SET search_path = __SCHEMA__ AS $$
  SELECT t.id, (SELECT count(*) FROM students s WHERE s.tenant_id = t.id) FROM tenants t $$;
REVOKE ALL ON FUNCTION platform_counts(), tenant_counts() FROM PUBLIC;
