"use client";
import { use, useEffect, useState } from "react"; import Shell from "@/components/Shell"; import { api } from "@/lib/api"; import { egp } from "@/lib/money";
const M: Record<string, string> = { cash: "نقدي", transfer: "تحويل", other: "أخرى" };
export default function Page({ params }: { params: Promise<{ no: string }> }) {
  const { no } = use(params); const [r, setR] = useState<any>(null); useEffect(() => { api("receipts/" + no).then(setR); }, [no]);
  return <Shell title={`إيصال ${no}`}>{() => !r ? <p className="text-muted">جارٍ التحميل…</p> : <div className="card max-w-md mx-auto space-y-2">
    <div className="text-center"><b className="text-lg">{r.teacher_name}</b><div className="text-sm text-muted">إيصال رقم <span className="num-ltr">{r.receipt_no}</span></div></div>
    {r.reversed && <p className="text-danger font-bold text-center">تم عكس هذه الدفعة</p>}
    <div>الطالب: <b>{r.student_name}</b> <span className="num-ltr text-muted">{r.student_code}</span></div>
    <ul className="text-sm">{r.allocations.map((a: any, i: number) => <li key={i} className="flex justify-between"><span>{a.booklet_title ?? `${a.group_name} · ${String(a.period_month).slice(0, 7)}`}</span><span>{egp(a.amount_piasters)}</span></li>)}</ul>
    <div className="flex justify-between border-t border-border pt-2 font-bold"><span>الإجمالي ({M[r.method]})</span><span>{egp(r.amount_piasters)}</span></div>
    <div className="text-sm text-muted">المحصّل: {r.received_by_name} · {new Date(r.received_at).toLocaleString("ar-EG", { timeZone: "Africa/Cairo" })}</div>
    <button className="btn-ghost w-full print:hidden" onClick={() => window.print()}>طباعة</button></div>}</Shell>;
}
