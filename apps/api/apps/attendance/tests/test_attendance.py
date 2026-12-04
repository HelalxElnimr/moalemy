from datetime import date, timedelta
from urllib.parse import unquote
from django.db import connection
from apps.accounts.tests.helpers import *
from apps.students.tests.test_students import staff

class P4(Base):
    def setUp(self):
        super().setUp(); self.tu, self.tt = self.teacher(); self.t, _ = self.api_login("01011111111")
        self.g = data(self.t.post("groups", {"name": "ر", "stage": "ثانوي", "grade_level": "3"})[1])["id"]
        self.s = [data(self.t.post("students", {"full_name": n, "parent_phone": f"0103333333{i}", "group_id": self.g})[1]) for i, n in enumerate(["أحمد", "بسمة", "جمال"])]
        self.qr = [data(self.t.post(f"students/{x['id']}/qr")[1])["qr_token"] for x in self.s]
    def sess(self, a=None, day=None, start="16:00", end="17:00", g=None):
        s, j = (a or self.t).post("sessions", {"group_id": g or self.g, "date": str(day or date.today()), "start_time": start, "end_time": end}); assert s == 201, j; return data(j)["id"]
    def open(self, sid): s, j = self.t.post(f"sessions/{sid}/attendance/open"); assert s == 200, j
    def scan(self, sid, i, a=None): return (a or self.t).post(f"sessions/{sid}/attendance/scan", {"qr": self.qr[i]})

class Flow(P4):
    def test_full_cycle_scan_manual_close_counts(self):
        sid = self.sess(); self.assertEqual(self.scan(sid, 0)[1]["error"]["code"], "SESSION_NOT_STARTED")
        self.open(sid); s, j = self.scan(sid, 0); self.assertEqual(s, 200, j); self.assertEqual((data(j)["student"]["full_name"], data(j)["counts"]), ("أحمد", {"present": 1, "expected": 3}))
        s, j = self.scan(sid, 0); self.assertEqual((s, err(j)), (409, "ATTENDANCE_ALREADY_RECORDED")); self.assertIn("أحمد", j["error"]["message_ar"])
        self.assertEqual(self.t.post(f"sessions/{sid}/attendance/manual", {"student_id": self.s[1]["id"], "reason": ""})[0], 400)
        self.assertEqual(self.t.post(f"sessions/{sid}/attendance/manual", {"student_id": self.s[1]["id"], "reason": "نسي الكود"})[0], 200)
        s, j = self.t.post(f"sessions/{sid}/attendance/close"); d = data(j); self.assertEqual((d["session"]["status"], d["counts"]), ("attendance_closed", {"present": 2, "absent": 1, "unmarked": 0, "expected": 3}))
        self.assertEqual(data(self.t.post(f"sessions/{sid}/attendance/close")[1])["counts"]["absent"], 1)         # idempotent, no extra rows
        with connection.cursor() as c: c.execute("SELECT count(*) FROM attendance_records WHERE session_id=%s", [sid]); self.assertEqual(c.fetchone()[0], 3)
        self.assertEqual(self.scan(sid, 2)[1]["error"]["code"], "SESSION_CLOSED")
        self.assertEqual(self.t.get("sessions?status=attendance_closed")[1]["data"][0]["present_count"], 2)
    def test_qr_rules(self):
        sid = self.sess(); self.open(sid)
        self.assertEqual(self.t.post(f"sessions/{sid}/attendance/scan", {"qr": "mq1." + self.qr[1]})[0], 200)       # spec prefix accepted
        self.assertEqual(self.t.post(f"sessions/{sid}/attendance/scan", {"qr": "garbage"})[1]["error"]["code"], "QR_INVALID")
        out = data(self.t.post("students", {"full_name": "خارج", "parent_phone": "01088888888"})[1]); q = data(self.t.post(f"students/{out['id']}/qr")[1])["qr_token"]
        s, j = self.t.post(f"sessions/{sid}/attendance/scan", {"qr": q}); self.assertEqual((s, err(j)), (422, "STUDENT_NOT_IN_GROUP"))
        self.t.post(f"students/{self.s[2]['id']}/qr"); self.assertEqual(self.scan(sid, 2)[1]["error"]["code"], "QR_INVALID")   # old code revoked by new issue
        self.teacher("01022222222", "آخر"); b, _ = self.api_login("01022222222"); gb = data(b.post("groups", {"name": "x", "stage": "a", "grade_level": "b"})[1])["id"]
        sb = self.sess(b, g=gb); b.post(f"sessions/{sb}/attendance/open"); self.assertEqual(b.post(f"sessions/{sb}/attendance/scan", {"qr": self.qr[0]})[1]["error"]["code"], "QR_INVALID")
    def test_cancelled_and_rescheduled_sessions_never_produce_absence(self):
        sid = self.sess(); s, j = self.t.post(f"sessions/{sid}/cancel", {"reason": "ظرف طارئ"}); self.assertEqual(data(j)["status"], "cancelled")
        self.assertEqual(self.t.post(f"sessions/{sid}/attendance/open")[0], 409); self.assertEqual(self.t.post(f"sessions/{sid}/attendance/close")[0], 409)
        with connection.cursor() as c: c.execute("SELECT count(*) FROM attendance_records"); self.assertEqual(c.fetchone()[0], 0)
        self.assertEqual(self.t.post(f"sessions/{sid}/cancel", {"reason": ""})[0], 400)
        s2 = self.sess(day=date.today() + timedelta(days=1)); tomorrow = date.today() + timedelta(days=2)
        s, j = self.t.post(f"sessions/{s2}/reschedule", {"date": str(tomorrow), "start_time": "18:00", "end_time": "19:00", "reason": "تأجيل"}); self.assertEqual(s, 200, j); self.assertTrue(data(j)["is_makeup"])
        old = [x for x in self.t.get("sessions")[1]["data"] if x["id"] == s2][0]; self.assertEqual(old["status"], "rescheduled"); self.assertEqual(old["rescheduled_to"], data(j)["id"])
    def test_slot_uniqueness_and_generate_is_idempotent(self):
        self.sess(); self.assertEqual(self.t.post("sessions", {"group_id": self.g, "date": str(date.today()), "start_time": "16:00", "end_time": "17:00"})[1]["error"]["code"], "SESSION_EXISTS")
        wd = (date.today().weekday() + 2) % 7
        self.t.patch(f"groups/{self.g}", {"schedules": [{"weekday": wd, "start_time": "10:00", "end_time": "11:00"}]})
        r = lambda: data(self.t.post("sessions/generate", {"group_id": self.g, "date_from": str(date.today()), "date_to": str(date.today() + timedelta(days=13))})[1])["created"]
        self.assertEqual(r(), 2); self.assertEqual(r(), 0)
        self.assertEqual(self.t.post("sessions/generate", {"group_id": self.g, "date_from": "2026-01-01", "date_to": "2026-12-31"})[0], 400)
    def test_late_joiner_and_leaver_expected_list(self):
        sid = self.sess(); self.t.delete(f"students/{self.s[2]['id']}/enrollments/{self.g}")        # left today: still expected today (ends_on >= date)
        self.open(sid); self.assertEqual(data(self.t.get(f"sessions/{sid}/attendance")[1])["counts"]["expected"], 3)
        with connection.cursor() as c: c.execute("UPDATE group_enrollments SET starts_on = current_date + 5 WHERE student_id=%s", [self.s[0]["id"]])
        self.assertEqual(data(self.t.get(f"sessions/{sid}/attendance")[1])["counts"]["expected"], 2)  # not yet enrolled that day

class Correction(P4):
    def closed(self):
        sid = self.sess(); self.open(sid); self.scan(sid, 0); self.t.post(f"sessions/{sid}/attendance/close"); return sid
    def test_correction_needs_reason_permission_and_updates_counts_with_history(self):
        sid = self.closed(); items = data(self.t.get(f"sessions/{sid}/attendance")[1])["items"]; absent = [i for i in items if i["status"] == "absent"][0]["attendance_id"]
        a = staff(self.t, perms=()); self.assertEqual(a.patch(f"attendance/{absent}", {"status": "present", "reason": "كان حاضراً"})[0], 403)
        b = staff(self.t, "ب", "01055555555", ["attendance.correct"]); self.assertEqual(b.patch(f"attendance/{absent}", {"status": "present", "reason": ""})[0], 400)
        self.assertEqual(b.patch(f"attendance/{absent}", {"status": "present", "reason": "كان حاضراً"})[0], 200)
        self.assertEqual(data(self.t.get(f"sessions/{sid}/attendance")[1])["counts"]["present"], 2); self.assertEqual(self.t.get("sessions")[1]["data"][0]["present_count"], 2)
        self.assertEqual(b.patch(f"attendance/{absent}", {"status": "present", "reason": "تكرار"})[1]["error"]["code"], "NO_CHANGE")
        with connection.cursor() as c:
            c.execute("SELECT old_status,new_status FROM attendance_corrections"); self.assertEqual(c.fetchall(), [("absent", "present")])
            with self.assertRaises(Exception): c.execute("UPDATE attendance_corrections SET reason='x'")   # append-only at DB level
    def test_other_teacher_cannot_correct(self):
        sid = self.closed(); aid = data(self.t.get(f"sessions/{sid}/attendance")[1])["items"][0]["attendance_id"]
        self.teacher("01022222222", "آخر"); b, _ = self.api_login("01022222222")
        self.assertEqual(b.patch(f"attendance/{aid}", {"status": "absent", "reason": "تخريب"})[0], 404)
        for p in (f"sessions/{sid}/attendance", f"sessions/{sid}/absentees"): self.assertEqual(b.get(p)[0], 404)
        self.assertEqual(b.post(f"sessions/{sid}/attendance/close")[0], 404)

class Absence(P4):
    def test_absentees_followups_and_roles(self):
        sid = self.sess(); self.open(sid); self.scan(sid, 0)
        self.assertEqual(self.t.get(f"sessions/{sid}/absentees")[1]["error"]["code"], "SESSION_STATE")    # only after close
        self.t.post(f"sessions/{sid}/attendance/close"); ab = data(self.t.get(f"sessions/{sid}/absentees")[1]); self.assertEqual({x["full_name"] for x in ab}, {"بسمة", "جمال"})
        sec = staff(self.t); stu = ab[0]["student_id"]
        self.assertEqual(sec.post(f"sessions/{sid}/absentees/{stu}/follow-ups", {"method": "call", "outcome": "no_answer"})[0], 201)
        with connection.cursor() as c: c.execute("UPDATE absence_follow_ups SET attempted_at = now() - interval '1 hour'")   # TestCase freezes now() in one transaction
        self.assertEqual(sec.post(f"sessions/{sid}/absentees/{stu}/follow-ups", {"method": "whatsapp", "outcome": "informed", "note": "قال مريض"})[0], 201)
        self.assertEqual(sec.post(f"sessions/{sid}/absentees/{stu}/follow-ups", {"method": "call", "outcome": "bogus"})[0], 400)
        row = [x for x in data(sec.get(f"sessions/{sid}/absentees")[1]) if x["student_id"] == stu][0]; self.assertEqual((row["last_outcome"], row["attempts"]), ("informed", 2))
        present = self.s[0]["id"]; self.assertEqual(self.t.post(f"sessions/{sid}/absentees/{present}/follow-ups", {"method": "call", "outcome": "informed"})[0], 404)
    def test_parent_sees_only_own_childs_attendance(self):
        sid = self.sess(); self.open(sid); self.scan(sid, 0); self.t.post(f"sessions/{sid}/attendance/close")
        tok = self.token_from_url(unquote(data(self.t.post(f"students/{self.s[0]['id']}/parent-invites")[1])["delivery"]["wa_link"]))
        p = Api(); p.post("auth/accept-invite", {"token": tok, "password": PW})
        d = data(p.get(f"parent/children/{self.s[0]['id']}/attendance")[1]); self.assertEqual((d["present"], d["absent"]), (1, 0))
        self.assertEqual(p.get(f"parent/children/{self.s[1]['id']}/attendance")[0], 404)
        self.assertEqual(p.post(f"sessions/{sid}/attendance/open")[0], 403); self.assertEqual(p.get(f"sessions/{sid}/absentees")[0], 403)
    def test_secretary_can_run_attendance_but_not_cancel_or_generate(self):
        sec = staff(self.t); sid = self.sess(sec); self.assertEqual(sec.post(f"sessions/{sid}/attendance/open")[0], 200); self.assertEqual(self.scan(sid, 0, sec)[0], 200)
        self.assertEqual(sec.post(f"sessions/{sid}/cancel", {"reason": "سبب"})[0], 403); self.assertEqual(sec.post("sessions/generate", {"group_id": self.g, "date_from": "2026-11-25", "date_to": "2026-11-26"})[0], 403)
        self.assertEqual(sec.post(f"sessions/{sid}/attendance/close")[0], 200)
