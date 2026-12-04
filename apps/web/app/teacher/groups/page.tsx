"use client";
import { useEffect, useState } from "react"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api"; import { Plus } from "lucide-react";
const DAYS = ["السبت", "الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة"];
export default function Page() {
  const [gs, setGs] = useState<any[] | null>(null); const [add, setAdd] = useState(false); const [msg, setMsg] = useState("");
  const [f, setF] = useState({ name: "", stage: "ثانوي", grade_level: "", fee: "", weekday: "0", start: "16:00", end: "17:30" });
  const load = () => api("groups").then(setGs); useEffect(() => { load(); }, []);
  return (<Shell title="المجموعات">{() => (<div className="space-y-4">
    <button className="btn" onClick={() => setAdd(!add)}><Plus size={18} />مجموعة جديدة</button>
    {add && <form className="card grid gap-3 sm:grid-cols-3" onSubmit={async e => { e.preventDefault(); setMsg(""); try { await api("groups", { method: "POST", body: { name: f.name, stage: f.stage, grade_level: f.grade_level, monthly_fee_piasters: Math.round(Number(f.fee || 0) * 100), schedules: [{ weekday: Number(f.weekday), start_time: f.start, end_time: f.end }] } }); setAdd(false); load(); } catch (er) { setMsg(er instanceof ApiErr ? er.message : "حدث خطأ"); } }}>
      <div><label className="label">اسم المجموعة</label><input required className="input" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} /></div>
      <div><label className="label">المرحلة</label><input required className="input" value={f.stage} onChange={e => setF({ ...f, stage: e.target.value })} /></div>
      <div><label className="label">الصف</label><input required className="input" value={f.grade_level} onChange={e => setF({ ...f, grade_level: e.target.value })} /></div>
      <div><label className="label">السعر الشهري (جنيه)</label><input type="number" min="0" className="input" dir="ltr" value={f.fee} onChange={e => setF({ ...f, fee: e.target.value })} /></div>
      <div><label className="label">اليوم</label><select className="input" value={f.weekday} onChange={e => setF({ ...f, weekday: e.target.value })}>{DAYS.map((d, i) => <option key={i} value={i}>{d}</option>)}</select></div>
      <div className="flex gap-2"><div className="flex-1"><label className="label">من</label><input type="time" className="input" value={f.start} onChange={e => setF({ ...f, start: e.target.value })} /></div><div className="flex-1"><label className="label">إلى</label><input type="time" className="input" value={f.end} onChange={e => setF({ ...f, end: e.target.value })} /></div></div>
      {msg && <p role="alert" className="err sm:col-span-3">{msg}</p>}<button className="btn sm:col-span-3">حفظ</button></form>}
    {!gs ? <p className="text-muted">جارٍ التحميل…</p> : gs.length === 0 ? <p className="text-muted">لا توجد مجموعات بعد.</p> :
      <ul className="grid gap-3 sm:grid-cols-2">{gs.map(g => <li key={g.id} className="card"><b>{g.name}</b><div className="text-sm text-muted">{g.stage} · {g.grade_level}</div>
        <div className="text-sm mt-2">{g.schedules.map((s: any) => `${DAYS[s.weekday]} ${s.start_time.slice(0, 5)}-${s.end_time.slice(0, 5)}`).join("، ")}</div>
        <div className="flex justify-between mt-2 text-sm"><span>{g.student_count} طالب</span><span className="num-ltr">{(g.monthly_fee_piasters / 100).toLocaleString("en")} EGP</span></div></li>)}</ul>}</div>)}</Shell>);
}
