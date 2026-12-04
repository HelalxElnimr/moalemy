-- Run ONCE in the Supabase SQL editor (as the postgres owner). Replace the placeholder password through the dashboard prompt;
-- do not paste real passwords into files or chat.
-- 1) private schema for the app, invisible to the Supabase Data API
CREATE SCHEMA IF NOT EXISTS moalemy;
REVOKE ALL ON SCHEMA moalemy FROM PUBLIC, anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA moalemy REVOKE ALL ON TABLES FROM anon, authenticated;
-- 2) runtime role: not owner, no BYPASSRLS, no DDL. The migration (run as owner) creates moalemy_app (NOLOGIN) and grants DML;
--    this login role inherits from it:
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='moalemy_app') THEN CREATE ROLE moalemy_app NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='moalemy_login') THEN CREATE ROLE moalemy_login LOGIN NOSUPERUSER NOBYPASSRLS IN ROLE moalemy_app PASSWORD 'CHANGE-ME-IN-DASHBOARD'; END IF;
END $$;
ALTER ROLE moalemy_login SET search_path = moalemy;
-- 3) in Dashboard > Settings > API turn the Data API OFF (or at least make sure 'moalemy' is not in "Exposed schemas").
