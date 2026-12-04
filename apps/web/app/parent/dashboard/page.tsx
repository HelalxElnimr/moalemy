"use client";
import { useEffect, useState } from "react"; import Shell from "@/components/Shell"; import { api } from "@/lib/api"; import { egp, STATUS_AR, STATUS_CLS } from "@/lib/money";
function Child({ c }: { c: any }) {
  const [a, setA] = useState<any>(null); const [f, setF] = useState<any>(null); const [x, setX] = useState<any[]>([]); useEffect(() => { api(`parent/children/${c.id}/attendance`).then(setA); api(`parent/children/${c.id}/finance`).then(setF); api<any[]>(`parent/children/${c.id}/exams`).then(setX); }, [c.id]);
  return <li className="card"><b>{c.full_name}</b><div className="text-sm text-muted">{c.teacher_name}{c.groups ? ` · ${c.groups}` : ""}</div>
    {a && <div className="flex gap-6 mt-3"><span className="text-success font-bold">حضور {a.present}</span><span className="text-danger font-bold">غياب {a.absent}</span></div>}{f && <div className="mt-3 border-t border-border pt-3 space-y-2"><div className="flex justify-between font-bold"><span>المتبقي</span><span className={f.total_remaining_piasters ? "text-danger" : "text-success"}>{egp(f.total_remaining_piasters)}</span></div>
      {f.charges.slice(0, 4).map((x: any) => <div key={x.id} className="flex justify-between text-sm"><span>{String(x.period_month).slice(0, 7)}</span><span className={`rounded-full px-2 ${STATUS_CLS[x.status]}`}>{STATUS_AR[x.status]}</span></div>)}
      {f.booklets.map((b: any) => <div key={b.id} className="flex justify-between text-sm"><span>{b.title}</span><span>{b.payment_status === "paid" ? "مدفوعة" : "غير مدفوعة"} · {b.delivery_status === "delivered" ? "تم الاستلام" : "لم تُستلم"}</span></div>)}</div>}{x.length > 0 && <div className="mt-3 border-t border-border pt-3 space-y-1"><b>الامتحانات</b>{x.slice(-5).map((e: any) => <div key={e.exam_id} className="flex justify-between text-sm"><span>{e.title} · {String(e.exam_date)}</span><span className="font-bold">{e.status === "absent_from_exam" ? "غائب" : `${e.score} / ${e.max_score}`}{e.passed === true ? " ✓" : e.passed === false ? " ✗" : ""}{e.rank ? ` · الترتيب ${e.rank} من ${e.of}` : ""}</span></div>)}</div>}</li>;
}
export default function Page() {
  const [k, setK] = useState<any[] | null>(null); useEffect(() => { api("parent/children").then(setK); }, []);
  return <Shell title="أبنائي">{() => !k ? <p className="text-muted">جارٍ التحميل…</p> : k.length === 0 ? <p className="text-muted">لا يوجد أبناء مرتبطون بحسابك.</p> : <ul className="space-y-3">{k.map(c => <Child key={c.id} c={c} />)}</ul>}</Shell>;
}
