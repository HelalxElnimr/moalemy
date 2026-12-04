"use client";
import { useCallback, useEffect, useMemo, useState } from "react"; import Link from "next/link"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api"; import { egp, STATUS_AR, STATUS_CLS } from "@/lib/money"; import { Wallet, CheckCircle2, Users } from "lucide-react";
const thisMonth = () => new Date().toLocaleDateString("en-CA", { timeZone: "Africa/Cairo" }).slice(0, 7);
export default function Page() {
  const [month, setMonth] = useState(thisMonth()); const [status, setStatus] = useState(""); const [rows, setRows] = useState<any[] | null>(null);
  const [pay, setPay] = useState<any>(null); const [amount, setAmount] = useState(""); const [method, setMethod] = useState("cash"); const [msg, setMsg] = useState(""); const [done, setDone] = useState<any>(null); const [adj, setAdj] = useState<any>(null); const [pays, setPays] = useState<any[]>([]); const loadPays = useCallback(() => api<any[]>(`payments?date=${new Date().toLocaleDateString("en-CA", { timeZone: "Africa/Cairo" })}`).then(setPays).catch(() => {}), []); useEffect(() => { loadPays(); }, [loadPays]);
  const key = useMemo(() => (pay ? crypto.randomUUID() : ""), [pay]);                 // one key per opened form: resubmitting cannot double charge
  const load = useCallback(() => api<any[]>(`finance/dues?month=${month}${status ? "&status=" + status : ""}`).then(setRows), [month, status]); useEffect(() => { load(); }, [load]);
  const total = (rows ?? []).reduce((a, r) => a + Math.max(r.remaining_piasters, 0), 0);
  const paid = (rows ?? []).reduce((a, r) => a + Math.max(r.paid_piasters, 0), 0);
  const due = (rows ?? []).reduce((a, r) => a + Math.max(r.due_piasters, 0), 0);
  return (<Shell title="الشهرية والتحصيل">{(me) => (<div className="space-y-5">
    <div className="grid gap-3 grid-cols-2 lg:grid-cols-3">
      <div className="stat"><span className="stat-icon"><Wallet size={22} /></span><span className="min-w-0"><span className="stat-label">إجمالي المتبقي</span><span className="stat-value block">{egp(total)}</span></span></div>
      <div className="stat"><span className="stat-icon"><CheckCircle2 size={22} /></span><span className="min-w-0"><span className="stat-label">المحصل هذا الشهر</span><span className="stat-value block">{egp(paid)}</span></span></div>
      <div className="stat col-span-2 lg:col-span-1"><span className="stat-icon"><Users size={22} /></span><span className="min-w-0"><span className="stat-label">المستحق / المدفوع</span><span className="stat-value block num">{egp(due)}</span></span></div>
    </div>

    <div className="flex flex-wrap gap-3 items-end">
      <div><label className="label">الشهر</label><input type="month" className="input" value={month} onChange={e => setMonth(e.target.value)} /></div>
      <div><label className="label">الحالة</label><select className="input" value={status} onChange={e => setStatus(e.target.value)}><option value="">الكل</option>{Object.entries(STATUS_AR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
      {me.active_context!.role === "teacher" && <button className="btn-ghost" onClick={async () => { const d = await api<any>("finance/charges/generate", { method: "POST", body: { month } }); setMsg(d.created ? `تم توليد ${d.created} مستحق` : "المستحقات مولدة بالفعل"); load(); }}>توليد مستحقات الشهر</button>}
    </div>
    {msg && <p role="status" className="text-muted text-sm">{msg}</p>}
    {done && <div className="card border-success"><b className="text-success">تم التحصيل</b> · إيصال رقم <span className="num">{done.receipt_no}</span> · {egp(done.amount_piasters)}{done.replayed ? " (تم تسجيلها سابقاً، لم تُخصم مرتين)" : ""} <Link className="underline ms-3" href={`/receipt/${done.receipt_no}`}>عرض الإيصال</Link></div>}
    {adj && <form className="card grid gap-3 sm:grid-cols-3 border-warning" onSubmit={async e => { e.preventDefault(); setMsg(""); const f = new FormData(e.currentTarget); const body: any = { kind: adj.kind, reason: f.get("reason") }; if (adj.payment_id) body.payment_id = adj.payment_id; else { body.charge_id = adj.charge_id; body.amount_piasters = Math.round(Number(f.get("amt")) * 100); } try { await api("finance/adjustments", { method: "POST", body }); setAdj(null); setMsg("تم التسجيل"); load(); loadPays(); } catch (er) { setMsg(er instanceof ApiErr ? er.message : "حدث خطأ"); } }}>
      <div className="sm:col-span-3"><b>{adj.kind === "reversal" ? "عكس دفعة" : "خصم"}</b> · {adj.label}</div>
      {!adj.payment_id && <div><label className="label">قيمة الخصم (جنيه)</label><input name="amt" required type="number" min="0.01" step="0.01" dir="ltr" className="input" /></div>}
      <div className="sm:col-span-2"><label className="label">السبب (إجباري)</label><input name="reason" required maxLength={300} className="input" /></div>
      <div className="flex gap-2"><button className="btn flex-1">تأكيد</button><button type="button" className="btn-ghost" onClick={() => setAdj(null)}>إلغاء</button></div></form>}
    {pay && <form className="card grid gap-3 sm:grid-cols-3 border-primary" onSubmit={async e => { e.preventDefault(); setMsg(""); try { const d = await api<any>("payments", { method: "POST", body: { student_id: pay.student_id, method, amount_piasters: Math.round(Number(amount) * 100), allocations: [{ charge_id: pay.id, amount_piasters: Math.round(Number(amount) * 100) }], idempotency_key: key } }); setDone(d); setPay(null); load(); loadPays(); } catch (er) { setMsg(er instanceof ApiErr ? er.message : "حدث خطأ"); } }}>
      <div className="sm:col-span-3"><b>{pay.student_name}</b> · المتبقي {egp(pay.remaining_piasters)}</div>
      <div><label className="label">المبلغ (جنيه)</label><input required type="number" min="0.01" step="0.01" max={pay.remaining_piasters / 100} dir="ltr" className="input" value={amount} onChange={e => setAmount(e.target.value)} /></div>
      <div><label className="label">طريقة الدفع</label><select className="input" value={method} onChange={e => setMethod(e.target.value)}><option value="cash">نقدي</option><option value="transfer">تحويل</option><option value="other">أخرى</option></select></div>
      <div className="flex gap-2 items-end"><button className="btn flex-1">تأكيد التحصيل</button><button type="button" className="btn-ghost" onClick={() => setPay(null)}>إلغاء</button></div></form>}
    {!rows ? <p className="text-muted text-sm">جارٍ التحميل…</p> : rows.length === 0 ? (
      <div className="empty"><div className="empty-icon"><Wallet size={26} /></div><b className="block">لا توجد مستحقات لهذا الشهر</b><p className="text-sm text-muted mt-1">ولّد مستحقات الشهر لتظهر هنا مع حالة كل طالب.</p></div>
    ) : (<>
      <div className="row-head"><span className="flex-1">الطالب</span><span className="w-24">مستحق</span><span className="w-24">مدفوع</span><span className="w-24">متبقي</span><span className="w-24">الحالة</span><span className="w-40 text-end">إجراء</span></div>
      <ul>{rows.map(r => <li key={r.id} className="row">
        <div className="flex-1 min-w-0"><b className="block truncate">{r.student_name}</b><div className="text-xs text-muted">{r.group_name}</div></div>
        <div className="grid grid-cols-3 gap-3 w-full md:hidden text-xs">
          <span className="text-muted">مستحق <b className="num block text-foreground">{egp(r.due_piasters)}</b></span>
          <span className="text-muted">مدفوع <b className="num block text-foreground">{egp(r.paid_piasters)}</b></span>
          <span className="text-muted">متبقي <b className="num block text-foreground">{egp(r.remaining_piasters)}</b></span>
        </div>
        <span className="hidden md:block w-24 num text-sm">{egp(r.due_piasters)}</span>
        <span className="hidden md:block w-24 num text-sm">{egp(r.paid_piasters)}</span>
        <span className="hidden md:block w-24 num text-sm font-bold">{egp(r.remaining_piasters)}</span>
        <span className="hidden md:block w-24"><span className={`pill ${STATUS_CLS[r.status]}`}>{STATUS_AR[r.status]}</span></span>
        <div className="flex items-center gap-2 w-full md:w-40 md:justify-end">
          <span className={`pill md:hidden ${STATUS_CLS[r.status]}`}>{STATUS_AR[r.status]}</span>
          {r.remaining_piasters > 0 && <button className="btn-ghost min-h-0 py-2 px-3 text-sm" onClick={() => setAdj({ kind: "discount", charge_id: r.id, label: r.student_name })}>خصم</button>}
          {r.remaining_piasters > 0 && <button className="btn min-h-0 py-2 px-4 text-sm" onClick={() => { setPay(r); setAmount(String(r.remaining_piasters / 100)); setDone(null); setMsg(""); }}>تحصيل</button>}
        </div></li>)}</ul></>)}
    {pays.length > 0 && <div className="card"><b>دفعات اليوم</b><ul className="text-sm mt-2 space-y-2">{pays.map(p => <li key={p.id} className="flex flex-wrap justify-between gap-2"><span>{p.student_name} · <span className="num">{egp(p.amount_piasters)}</span> · إيصال <Link className="underline num" href={`/receipt/${p.receipt_no}`}>{p.receipt_no}</Link>{p.reversed && <b className="text-danger"> (معكوسة)</b>}</span>
      {!p.reversed && me.active_context!.role === "teacher" && <button className="underline text-danger" onClick={() => setAdj({ kind: "reversal", payment_id: p.id, label: `${p.student_name} · ${egp(p.amount_piasters)}` })}>عكس</button>}</li>)}</ul></div>}
  </div>)}</Shell>);
}
