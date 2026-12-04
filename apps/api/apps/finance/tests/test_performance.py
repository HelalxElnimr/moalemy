"""Performance check on synthetic data only (no real students): 1,000 students, 12 months of charges. Run: python manage.py test apps.finance.tests.test_performance"""
import time, uuid
from django.db import connection
from apps.accounts.tests.helpers import Base, Api, PW

class Perf(Base):
    def test_dues_and_students_list_with_1000_students_12_months(self):
        u, t = self.teacher()
        with connection.cursor() as c:
            c.execute("""INSERT INTO students(tenant_id,code,full_name,parent_phone_e164,created_by)
                         SELECT %s,'P-'||g,'طالب '||g,'+2010'||lpad((10000000+g)::text,8,'0'),%s FROM generate_series(1,1000) g""", [str(t.id), str(u.id)])
            c.execute("INSERT INTO groups(tenant_id,name,stage,grade_level,monthly_fee_piasters,created_by) VALUES (%s,'مجموعة','ثانوي','3',20000,%s) RETURNING id", [str(t.id), str(u.id)]); gid = c.fetchone()[0]
            c.execute("""INSERT INTO student_charges(tenant_id,student_id,group_id,period_month,amount_piasters,created_by)
                         SELECT s.tenant_id,s.id,%s,(date_trunc('month',now())-(m||' month')::interval)::date,20000,%s FROM students s, generate_series(0,11) m WHERE s.tenant_id=%s""", [str(gid), str(u.id), str(t.id)])
            c.execute("INSERT INTO payment_transactions(tenant_id,student_id,amount_piasters,method,received_by,idempotency_key) SELECT tenant_id,id,20000,'cash',%s,gen_random_uuid() FROM students WHERE tenant_id=%s LIMIT 500", [str(u.id), str(t.id)])
            c.execute("SELECT count(*) FROM student_charges WHERE tenant_id=%s", [str(t.id)]); self.assertEqual(c.fetchone()[0], 12000)
            c.execute("SELECT column_name FROM information_schema.columns WHERE table_name='student_charges' ORDER BY ordinal_position"); cols = [r[0] for r in c.fetchall()]
        a, _ = self.api_login("01011111111")
        t0 = time.time(); s, j = a.get("students"); d1 = time.time() - t0
        t0 = time.time(); s2, j2 = a.get("students?q=%D8%B7%D8%A7%D9%84%D8%A8%20500"); d2 = time.time() - t0
        t0 = time.time(); s3, _ = a.get("finance/dues?month=" + __import__("datetime").date.today().replace(day=1).isoformat()); d3 = time.time() - t0
        print(f"\nPERF students list {d1*1000:.0f} ms ({s}), search {d2*1000:.0f} ms ({s2}), dues {d3*1000:.0f} ms ({s3}); charge columns: {cols}")
        self.assertTrue(s == 200 and s2 == 200 and s3 == 200)
        for d in (d1, d2, d3): self.assertLess(d, 1.5)
