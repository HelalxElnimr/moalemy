"use client";
import { useEffect, useState } from "react"; import Link from "next/link"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api"; import { Plus } from "lucide-react";
export default function Page() {
  const [xs, setXs] = useState<any[] | null>(null); const [gs, setGs] = useState<any[]>([]); const [add, setAdd] = useState(false); const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  const load = () => api<any[]>("exams").then(setXs).catch(e => setErr(e instanceof ApiErr ? e.message : "حدث خطأ")); useEffect(() => { load(); api<any[]>("groups").then(setGs).catch(() => {}); }, []);
  return (<Shell title="الامتحانات">{(me) => (<div className="space-y-4">
    {me.active_context!.role === "teacher" && <button className="btn" onClick={() => setAdd(!add)}><Plus size={18} /> امتحان جديد</button>}
    {add && <form className="card grid gap-3 sm:grid-cols-2" onSubmit={async e => { e.preventDefault(); setMsg(""); const f = new FormData(e.currentTarget); try { await api("exams", { method: "POST", body: { group_id: f.get("g"), title: f.get("t"), exam_date: f.get("d"), max_score: f.get("m"), pass_score: f.get("p") || null, description: f.get("n") || "", show_rank: f.get("r") === "on" } }); setAdd(false); load(); } catch (er) { setMsg(er instanceof ApiErr ? er.message : "حدث خطأ"); } }}>
      <div><label className="label">المجموعة</label><select name="g" required className="input">{gs.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}</select></div>
      <div><label className="label">اسم الامتحان</label><input name="t" required maxLength={160} className="input" /></div>
      <div><label className="label">التاريخ</label><input name="d" type="date" required className="input" /></div>
      <div><label className="label">الدرجة النهائية</label><input name="m" required type="number" step="0.01" min="0.01" dir="ltr" className="input" /></div>
      <div><label className="label">حد النجاح (اختياري)</label><input name="p" type="number" step="0.01" min="0" dir="ltr" className="input" /></div>
      <div><label className="label">ملاحظات</label><input name="n" className="input" /></div>
      <label className="flex items-center gap-2 sm:col-span-2"><input name="r" type="checkbox" /> إظهار الترتيب لولي الأمر</label>
      {msg && <p role="alert" className="text-danger sm:col-span-2">{msg}</p>}<button className="btn sm:col-span-2">حفظ</button></form>}
    {err && <p role="alert" className="text-danger">{err}</p>}
    {!xs ? (!err && <p className="text-muted">جارٍ التحميل…</p>) : xs.length === 0 ? <p className="text-muted">لا توجد امتحانات بعد.</p> : <ul className="space-y-3">{xs.map(x => <li key={x.id}><Link href={`/teacher/exams/${x.id}`} className="card flex flex-wrap items-center justify-between gap-2"><div><b>{x.title}</b><div className="text-sm text-muted">{x.group_name} · {x.exam_date} · من {x.max_score}</div></div>
      <div className="text-sm"><span className="num-ltr">{x.results_count}</span> درجة · <span className={x.published ? "text-success font-bold" : "text-muted"}>{x.published ? "منشور لولي الأمر" : "غير منشور"}</span></div></Link></li>)}</ul>}</div>)}</Shell>);
}
