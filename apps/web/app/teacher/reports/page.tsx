"use client";
import { useEffect, useState } from "react"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api"; import { egp } from "@/lib/money";
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Africa/Cairo" });
function Box({ t, d }: { t: string; d: any }) { return <div className="card"><div className="text-muted text-sm">{t}</div><b className="text-xl num-ltr">{egp(d.total_piasters)}</b><div className="text-sm text-muted">{d.payments} دفعة</div>
  {d.by_secretary.length > 0 && <div className="mt-2 text-sm"><b>حسب السكرتير</b>{d.by_secretary.map((x: any) => <div key={x.secretary} className="flex justify-between"><span>{x.secretary}</span><span>{egp(x.total)}</span></div>)}</div>}
  {d.by_group.length > 0 && <div className="mt-2 text-sm"><b>حسب المجموعة</b>{d.by_group.map((x: any) => <div key={x.group_name} className="flex justify-between"><span>{x.group_name}</span><span>{egp(x.total)}</span></div>)}</div>}</div>; }
export default function Page() {
  const [day, setDay] = useState(today()); const [month, setMonth] = useState(today().slice(0, 7)); const [a, setA] = useState<any>(null); const [m, setM] = useState<any>(null); const [o, setO] = useState<any>(null); const [err, setErr] = useState("");
  useEffect(() => { setErr(""); api(`finance/reports/daily?date=${day}`).then(setA).catch(e => setErr(e instanceof ApiErr ? e.message : "حدث خطأ")); }, [day]);
  useEffect(() => { api(`finance/reports/monthly?month=${month}`).then(setM).catch(() => {}); api("finance/reports/overdue").then(setO).catch(() => {}); }, [month]);
  return (<Shell title="التقارير المالية">{() => <div className="space-y-4">
    {err && <p role="alert" className="text-danger">{err}</p>}
    <div className="flex flex-wrap gap-3"><div><label className="label">اليوم</label><input type="date" className="input" value={day} onChange={e => setDay(e.target.value)} /></div><div><label className="label">الشهر</label><input type="month" className="input" value={month} onChange={e => setMonth(e.target.value)} /></div></div>
    <div className="grid gap-3 sm:grid-cols-2">{a && <Box t={`تحصيل يوم ${day}`} d={a} />}{m && <Box t={`تحصيل شهر ${month}`} d={m} />}</div>
    {o && <div className="card"><b>المتأخرات</b> · {o.count} مستحق · إجمالي <b>{egp(o.total_remaining_piasters)}</b><ul className="text-sm mt-2 space-y-1">{o.items.slice(0, 50).map((x: any) => <li key={x.id} className="flex justify-between"><span>{x.student_name} · {String(x.period_month).slice(0, 7)} · {x.group_name}</span><span>{egp(x.remaining_piasters)}</span></li>)}</ul></div>}
    <p className="text-sm text-muted">الدفعات المعكوسة لا تُحتسب. الأرقام بتوقيت القاهرة.</p></div>}</Shell>);
}
