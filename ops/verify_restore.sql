-- Sanity checks after a restore (psql -f). Counts must be plausible; the three booleans must be true.
SELECT 'tenants' t, count(*) FROM tenants UNION ALL SELECT 'users', count(*) FROM users UNION ALL SELECT 'students', count(*) FROM students
UNION ALL SELECT 'payments', count(*) FROM payment_transactions UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs;
SELECT (SELECT bool_and(relrowsecurity) FROM pg_class WHERE relname IN ('students','student_charges','payment_transactions','attendance_records','exam_results','audit_logs')) AS rls_on,
       (SELECT count(*) = 0 FROM student_charges c LEFT JOIN students s ON s.tenant_id=c.tenant_id AND s.id=c.student_id WHERE s.id IS NULL) AS no_orphan_charges,
       (SELECT count(*) > 0 FROM pg_trigger WHERE tgname ILIKE '%append%' OR tgname ILIKE '%immutable%') AS append_only_triggers_present;
