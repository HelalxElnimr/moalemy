from urllib.parse import unquote
from django.db import connection
from apps.accounts.models import TenantMembership
from apps.accounts.tests.helpers import *

def staff(t, name="منى", phone="01044444444", perms=()):
    s, j = t.post("secretaries", {"full_name": name, "phone": phone, "permissions": list(perms)})
    a = Api(); a.post("auth/accept-invite", {"token": Base.token_from_url(None, data(j)["invite_url"]), "password": PW}); return a

class P3(Base):
    def setUp(self):
        super().setUp(); self.tu, self.tt = self.teacher(); self.t, _ = self.api_login("01011111111")
    def grp(self, a=None, name="رياضيات ثانوية", fee=15000):
        s, j = (a or self.t).post("groups", {"name": name, "stage": "ثانوي", "grade_level": "الصف الثالث", "monthly_fee_piasters": fee, "schedules": [{"weekday": 0, "start_time": "16:00", "end_time": "17:30"}]}); return s, j
    def stu(self, a=None, name="خالد", parent="01033333333", **k):
        return (a or self.t).post("students", {"full_name": name, "parent_phone": parent, **k})

class Groups(P3):
    def test_create_with_schedule_and_validation(self):
        s, j = self.grp(); self.assertEqual(s, 201, j); self.assertEqual(data(j)["schedules"][0]["start_time"][:5], "16:00"); self.assertEqual(data(j)["monthly_fee_piasters"], 15000)
        s, j = self.t.post("groups", {"name": "x", "stage": "a", "grade_level": "b", "schedules": [{"weekday": 0, "start_time": "17:00", "end_time": "16:00"}]}); self.assertEqual(s, 400)
        self.assertEqual(self.t.post("groups", {"name": "x", "stage": "a", "grade_level": "b", "monthly_fee_piasters": -5})[0], 400)
        self.assertEqual(self.t.post("groups", {"name": "x", "stage": "a", "grade_level": "b", "schedules": [{"weekday": 9, "start_time": "10:00", "end_time": "11:00"}]})[0], 400)
    def test_secretary_needs_permission_for_groups_and_prices(self):
        a = staff(self.t); self.assertEqual(self.grp(a)[0], 403)
        b = staff(self.t, "س", "01055555555", ["groups.create"])
        self.assertEqual(self.grp(b, fee=15000)[0], 403)                      # groups.create alone cannot set prices
        self.assertEqual(self.grp(b, fee=0)[0], 201)
        c = staff(self.t, "ص", "01066666666", ["groups.create", "prices.edit"]); self.assertEqual(self.grp(c, "مجموعة 2")[0], 201)
    def test_update_and_archive_rules(self):
        gid = data(self.grp()[1])["id"]; sid = data(self.stu(group_id=gid)[1])["id"]
        s, j = self.t.patch(f"groups/{gid}", {"monthly_fee_piasters": 20000, "location": "السنتر"}); self.assertEqual((s, data(j)["monthly_fee_piasters"]), (200, 20000))
        self.assertEqual(self.t.delete(f"groups/{gid}")[1]["error"]["code"], "GROUP_NOT_EMPTY")
        self.t.delete(f"students/{sid}/enrollments/{gid}"); self.assertEqual(self.t.delete(f"groups/{gid}")[0], 200); self.assertEqual(self.t.get("groups")[1]["data"], [])
    def test_isolation_between_teachers(self):
        gid = data(self.grp()[1])["id"]; sid = data(self.stu()[1])["id"]
        self.teacher("01022222222", "آخر"); b, _ = self.api_login("01022222222")
        self.assertEqual(b.get(f"groups/{gid}")[0], 404); self.assertEqual(b.get(f"students/{sid}")[0], 404)
        self.assertEqual(b.patch(f"students/{sid}", {"full_name": "x"})[0], 404); self.assertEqual(b.post(f"students/{sid}/qr")[0], 404)
        self.assertEqual(b.post(f"students/{sid}/enrollments", {"group_id": gid})[0], 404)
        self.assertEqual(b.get("students")[1]["data"]["total"], 0); self.assertEqual(b.get("groups")[1]["data"], [])
        # cross-tenant enroll: my student into THEIR group
        g2 = data(self.grp(b, "ج2")[1])["id"]; self.assertEqual(self.t.post(f"students/{sid}/enrollments", {"group_id": g2})[0], 404)

class Students(P3):
    def test_create_codes_phone_rules_search(self):
        s, j = self.stu(student_phone="٠١٠٢٢٢٢٢٢٢٢"); self.assertEqual(s, 201, j); self.assertEqual(data(j)["code"], "ST-1001"); self.assertEqual(data(j)["student_phone_e164"], "+201022222222")
        self.assertEqual(data(self.stu(name="سلمى", parent="01055555555")[1])["code"], "ST-1002")
        self.assertEqual(self.stu(name="x", parent="+14155550123")[1]["error"]["code"], "INVALID_PHONE")
        self.assertEqual(self.stu(name="")[0], 400)
        self.assertEqual(self.t.get("students?q=سلم")[1]["data"]["total"], 1); self.assertEqual(self.t.get("students?q=ST-1001")[1]["data"]["total"], 1)
        self.assertEqual(self.t.get("students?q=%25")[1]["data"]["total"], 0)       # wildcard not injectable
        self.assertEqual(self.t.get("students?q=' OR 1=1 --")[1]["data"]["total"], 0)
    def test_same_code_sequence_per_tenant(self):
        self.stu(); self.teacher("01022222222", "آخر"); b, _ = self.api_login("01022222222"); self.assertEqual(data(self.stu(b)[1])["code"], "ST-1001")
    def test_enroll_transfer_history_and_duplicates(self):
        g1 = data(self.grp()[1])["id"]; g2 = data(self.grp(name="فيزياء")[1])["id"]; sid = data(self.stu(group_id=g1)[1])["id"]
        self.assertEqual(self.t.post(f"students/{sid}/enrollments", {"group_id": g1})[1]["error"]["code"], "ALREADY_ENROLLED")
        s, j = self.t.post(f"students/{sid}/transfer", {"from_group_id": g1, "to_group_id": g2}); self.assertEqual(s, 200, j); self.assertEqual([g["group_id"] for g in data(j)["groups"]], [g2])
        with connection.cursor() as c: c.execute("SELECT count(*), count(ends_on) FROM group_enrollments WHERE student_id=%s", [sid]); self.assertEqual(c.fetchone(), (2, 1))   # history kept
        self.assertEqual(self.t.get(f"students?group_id={g2}")[1]["data"]["total"], 1); self.assertEqual(self.t.get(f"students?group_id={g1}")[1]["data"]["total"], 0)
    def test_secretary_permissions_on_students(self):
        a = staff(self.t); s, j = self.stu(a, name="سكرتير أضاف"); self.assertEqual(s, 201)                  # may add students
        sid = data(j)["id"]
        self.assertEqual(a.patch(f"students/{sid}", {"full_name": "x"})[0], 403)                          # editing needs students.edit
        self.assertEqual(a.post(f"students/{sid}/archive")[0], 403)                                       # archive teacher-only
        self.assertEqual(a.get(f"students/{sid}")[0], 200)
    def test_edit_secretary_with_permission_and_parent_phone_change_revokes_link(self):
        a = staff(self.t, perms=("students.edit",)); sid = data(self.stu()[1])["id"]
        s, j = self.t.post(f"students/{sid}/parent-invites"); tok = self.token_from_url(unquote(data(j)["delivery"]["wa_link"]))
        p = Api(); p.post("auth/accept-invite", {"token": tok, "password": PW}); self.assertEqual(len(data(p.get("parent/children")[1])), 1)
        self.assertEqual(a.patch(f"students/{sid}", {"teacher_notes": "ملاحظة"})[0], 200)
        self.assertEqual(a.patch(f"students/{sid}", {"parent_phone": "01066666666"})[0], 200)
        self.assertEqual(data(p.get("parent/children")[1]), [])          # old parent loses access to the child immediately
    def test_archive_restore_and_qr(self):
        g = data(self.grp()[1])["id"]; sid = data(self.stu(group_id=g)[1])["id"]
        s, j = self.t.post(f"students/{sid}/qr"); tok = data(j)["qr_token"]; self.assertEqual(s, 201); self.assertGreaterEqual(len(tok), 20)
        with connection.cursor() as c: c.execute("SELECT count(*) FROM student_qr_credentials WHERE token_hash = convert_to(%s,'UTF8')", [tok]); self.assertEqual(c.fetchone()[0], 0)   # not stored raw
        self.assertEqual(data(self.t.get(f"qr/{tok}")[1])["id"], sid)
        tok2 = data(self.t.post(f"students/{sid}/qr")[1])["qr_token"]; self.assertEqual(self.t.get(f"qr/{tok}")[0], 404); self.assertEqual(self.t.get(f"qr/{tok2}")[0], 200)   # rotation revokes the old one
        self.assertEqual(self.t.post(f"students/{sid}/archive")[0], 200); self.assertEqual(self.t.get(f"qr/{tok2}")[0], 404)
        self.assertEqual(self.t.get("students")[1]["data"]["total"], 0); self.assertEqual(self.t.get("students?status=archived")[1]["data"]["total"], 1)
        self.assertEqual(self.t.get(f"groups/{g}")[1]["data"]["student_count"], 0)
        self.teacher("01022222222", "آخر"); b, _ = self.api_login("01022222222"); self.assertEqual(b.get(f"qr/{tok2}")[0], 404)
    def test_qr_from_other_tenant_does_not_resolve(self):
        sid = data(self.stu()[1])["id"]; tok = data(self.t.post(f"students/{sid}/qr")[1])["qr_token"]
        self.teacher("01022222222", "آخر"); b, _ = self.api_login("01022222222"); self.assertEqual(b.get(f"qr/{tok}")[0], 404)
    def test_audit_trail(self):
        sid = data(self.stu()[1])["id"]; self.t.patch(f"students/{sid}", {"full_name": "اسم جديد"})
        with connection.cursor() as c: c.execute("SELECT action FROM audit_logs WHERE entity_id=%s ORDER BY id", [sid]); self.assertEqual([r[0] for r in c.fetchall()], ["student.create", "student.update"])

class ParentView(P3):
    def test_parent_sees_only_own_children_and_no_staff_endpoints(self):
        s1 = data(self.stu(name="ابني")[1])["id"]; self.stu(name="غريب", parent="01077777777")
        tok = self.token_from_url(unquote(data(self.t.post(f"students/{s1}/parent-invites")[1])["delivery"]["wa_link"]))
        p = Api(); p.post("auth/accept-invite", {"token": tok, "password": PW}); d = data(p.get("parent/children")[1])
        self.assertEqual([c["full_name"] for c in d], ["ابني"]); self.assertNotIn("teacher_notes", d[0]); self.assertNotIn("parent_phone_e164", d[0])
        for path in ("students", "groups", "subjects"): self.assertEqual(p.get(path)[0], 403, path)
        self.assertEqual(p.get(f"students/{s1}")[0], 403); self.assertEqual(self.t.get("parent/children")[0], 403); self.assertEqual(Api().get("students")[0], 401)
