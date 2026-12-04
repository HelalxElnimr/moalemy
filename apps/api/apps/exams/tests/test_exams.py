from django.db import connection, DatabaseError, transaction
from urllib.parse import unquote
from apps.accounts.tests.helpers import *
from apps.students.tests.test_students import staff

class P6(Base):
    def setUp(self):
        super().setUp(); self.tu, self.tt = self.teacher(); self.t, _ = self.api_login("01011111111")
        self.g = data(self.t.post("groups", {"name": "ر", "stage": "ثانوي", "grade_level": "3", "monthly_fee_piasters": 20000})[1])["id"]
        self.s = [data(self.t.post("students", {"full_name": n, "parent_phone": f"0103333333{i}", "group_id": self.g})[1])["id"] for i, n in enumerate(["أحمد", "بسمة", "جاسر", "دينا"])]
        self.e = data(self.t.post("exams", {"group_id": self.g, "title": "شهري 1", "exam_date": "2026-11-20", "max_score": "50", "pass_score": "25"})[1])["id"]
    def save(self, items, a=None, e=None): return (a or self.t).put(f"exams/{e or self.e}/results", {"results": items})
    def detail(self, a=None): return data((a or self.t).get(f"exams/{self.e}")[1])

class Validation(P6):
    def test_creation_rules(self):
        for bad in ({"max_score": "0"}, {"max_score": "-5"}, {"max_score": "abc"}, {"pass_score": "60"}, {"max_score": "10.123"}):
            self.assertEqual(self.t.post("exams", {"group_id": self.g, "title": "x", "exam_date": "2026-11-20", **{"max_score": "50", **bad}})[0], 400, bad)
    def test_score_rules(self):
        self.assertEqual(self.save([{"student_id": self.s[0], "score": "50.5"}])[0], 400)          # above max
        self.assertEqual(self.save([{"student_id": self.s[0], "score": "-1"}])[0], 400)            # negative
        self.assertEqual(self.save([{"student_id": self.s[0], "score": "NaN"}])[0], 400)
        self.assertEqual(self.save([{"student_id": self.s[0], "status": "absent_from_exam", "score": "0"}])[0], 400)
        self.assertEqual(self.save([{"student_id": self.s[0], "status": "scored"}])[0], 400)       # score missing
        self.assertEqual(self.save([{"student_id": self.s[0], "score": "5"}, {"student_id": self.s[0], "score": "6"}])[0], 400)   # duplicate in request
        self.assertEqual(self.detail()["stats"]["entered"], 0)
    def test_atomic_one_bad_row_saves_nothing(self):
        self.assertEqual(self.save([{"student_id": self.s[0], "score": "40"}, {"student_id": self.s[1], "score": "99"}])[0], 400); self.assertEqual(self.detail()["stats"]["entered"], 0)
    def test_student_outside_group_refused(self):
        g2 = data(self.t.post("groups", {"name": "ب", "stage": "ثانوي", "grade_level": "3", "monthly_fee_piasters": 1})[1])["id"]
        o = data(self.t.post("students", {"full_name": "غريب", "parent_phone": "01055555555", "group_id": g2})[1])["id"]
        self.assertEqual(self.save([{"student_id": o, "score": "10"}])[0], 400)
    def test_absent_is_not_zero(self):
        self.save([{"student_id": self.s[0], "status": "absent_from_exam"}, {"student_id": self.s[1], "score": "0"}, {"student_id": self.s[2], "score": "30"}])
        d = self.detail(); by = {x["student_id"]: x for x in d["students"]}
        self.assertEqual(by[self.s[0]]["status"], "absent_from_exam"); self.assertIsNone(by[self.s[0]]["score"]); self.assertEqual(by[self.s[1]]["score"], 0.0)
        self.assertEqual(d["stats"]["scored"], 2); self.assertEqual(d["stats"]["absent"], 1); self.assertEqual(d["stats"]["average"], 15.0)   # absent excluded from the average
    def test_db_refuses_even_if_app_is_bypassed(self):
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as c:
            c.execute("INSERT INTO exam_results(tenant_id,exam_id,student_id,status,score,entered_by) SELECT tenant_id,id,(SELECT id FROM students LIMIT 1),'scored',999,created_by FROM exams")
    def test_max_cannot_change_after_results(self):
        self.save([{"student_id": self.s[0], "score": "40"}]); self.assertEqual(self.t.patch(f"exams/{self.e}", {"max_score": "20"})[0], 409)
        self.assertEqual(self.t.patch(f"exams/{self.e}", {"title": "جديد"})[0], 200)

class Stats(P6):
    def test_stats_rank_and_ties(self):
        self.save([{"student_id": self.s[0], "score": "40"}, {"student_id": self.s[1], "score": "40"}, {"student_id": self.s[2], "score": "20"}, {"student_id": self.s[3], "status": "absent_from_exam"}])
        d = self.detail(); st = d["stats"]
        self.assertEqual((st["highest"], st["lowest"], st["average"], st["pass_rate"]), (40.0, 20.0, 33.33, 66.7))
        by = {x["student_id"]: x for x in d["students"]}; self.assertEqual([by[i]["rank"] for i in self.s], [1, 1, 3, None])
    def test_no_pass_score_no_pass_rate(self):
        e2 = data(self.t.post("exams", {"group_id": self.g, "title": "ب", "exam_date": "2026-11-21", "max_score": "10"})[1])["id"]
        self.save([{"student_id": self.s[0], "score": "7"}], e=e2); self.assertIsNone(data(self.t.get(f"exams/{e2}")[1])["stats"]["pass_rate"])
    def test_progress_over_exams(self):
        e2 = data(self.t.post("exams", {"group_id": self.g, "title": "شهري 2", "exam_date": "2026-12-20", "max_score": "20"})[1])["id"]
        self.save([{"student_id": self.s[0], "score": "25"}]); self.save([{"student_id": self.s[0], "score": "15"}], e=e2)
        p = data(self.t.get(f"students/{self.s[0]}/exam-progress")[1]); self.assertEqual([x["percentage"] for x in p], [50.0, 75.0]); self.assertEqual([x["passed"] for x in p], [True, None])

class History(P6):
    def test_changes_recorded_unchanged_not(self):
        self.save([{"student_id": self.s[0], "score": "30"}]); j = data(self.save([{"student_id": self.s[0], "score": "30"}])[1]); self.assertEqual(j["changed"], 0)
        self.save([{"student_id": self.s[0], "score": "35"}]); self.save([{"student_id": self.s[0], "status": "absent_from_exam"}])
        h = data(self.t.get(f"exams/{self.e}/students/{self.s[0]}/history")[1]); self.assertEqual([(x["old_score"], x["new_score"], x["new_status"]) for x in h],
            [(None, 30.0, "scored"), (30.0, 35.0, "scored"), (35.0, None, "absent_from_exam")])
    def test_history_is_append_only(self):
        self.save([{"student_id": self.s[0], "score": "30"}])
        for q in ("UPDATE exam_result_history SET new_score=50", "DELETE FROM exam_result_history"):
            with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as c: c.execute(q)
    def test_audit_logged(self):
        self.save([{"student_id": self.s[0], "score": "30"}])
        with connection.cursor() as c: c.execute("SELECT count(*) FROM audit_logs WHERE action='exam.results.save'"); self.assertEqual(c.fetchone()[0], 1)

class Access(P6):
    def test_secretary_view_needs_permission_never_edits(self):
        self.save([{"student_id": self.s[0], "score": "30"}]); sec = staff(self.t); self.assertEqual(sec.get(f"exams/{self.e}")[0], 403)
        sec2 = staff(self.t, "س", "01044444445", ["grades.view"]); self.assertEqual(sec2.get(f"exams/{self.e}")[0], 200)
        self.assertEqual(self.save([{"student_id": self.s[0], "score": "1"}], a=sec2)[0], 403); self.assertEqual(sec2.post("exams", {"group_id": self.g, "title": "x", "exam_date": "2026-11-20", "max_score": "5"})[0], 403)
        self.assertEqual(sec2.post(f"exams/{self.e}/publish", {"published": True})[0], 403)
    def test_other_teacher_isolated(self):
        self.teacher("01022222222", "آخر"); b, _ = self.api_login("01022222222")
        self.assertEqual(b.get(f"exams/{self.e}")[0], 404); self.assertEqual(self.save([{"student_id": self.s[0], "score": "1"}], a=b)[0], 404)
        self.assertEqual(data(b.get("exams")[1]), []); self.assertEqual(b.get(f"students/{self.s[0]}/exam-progress")[0], 404)
        self.assertEqual(b.post("exams", {"group_id": self.g, "title": "x", "exam_date": "2026-11-20", "max_score": "5"})[0], 400)
        self.assertEqual(b.post(f"exams/{self.e}/publish", {"published": True})[0], 404)

class ParentView(P6):
    def parent(self, i=0):
        tok = self.token_from_url(unquote(data(self.t.post(f"students/{self.s[i]}/parent-invites")[1])["delivery"]["wa_link"]))
        p = Api(); p.post("auth/accept-invite", {"token": tok, "password": PW}); return p
    def test_parent_sees_only_published_own_child(self):
        self.save([{"student_id": self.s[0], "score": "40"}, {"student_id": self.s[1], "score": "45"}]); p = self.parent(0)
        self.assertEqual(data(p.get(f"parent/children/{self.s[0]}/exams")[1]), [])            # not published yet
        self.assertEqual(self.t.post(f"exams/{self.e}/publish", {"published": True})[0], 200)
        r = data(p.get(f"parent/children/{self.s[0]}/exams")[1]); self.assertEqual(len(r), 1); self.assertEqual(r[0]["score"], 40.0); self.assertNotIn("rank", r[0])   # rank hidden unless teacher chose
        self.assertEqual(p.get(f"parent/children/{self.s[1]}/exams")[0], 404)
        self.assertEqual(p.get(f"exams/{self.e}")[0], 403)
        self.t.patch(f"exams/{self.e}", {"show_rank": True}); r = data(p.get(f"parent/children/{self.s[0]}/exams")[1]); self.assertEqual((r[0]["rank"], r[0]["of"]), (2, 2))
        self.t.post(f"exams/{self.e}/publish", {"published": False}); self.assertEqual(data(p.get(f"parent/children/{self.s[0]}/exams")[1]), [])
    def test_cannot_publish_empty(self): self.assertEqual(self.t.post(f"exams/{self.e}/publish", {"published": True})[0], 409)
