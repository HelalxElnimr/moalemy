"use client";
import { useEffect, useMemo, useState } from "react"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api"; import { egp } from "@/lib/money";
export default function Page() {
  const [bs, setBs] = useState<any[]>([]); const [sts, setSts] = useState<any[]>([]); const [sid, setSid] = useState(""); const [os, setOs] = useState<any[]>([]); const [msg, setMsg] = useState(""); const [pay, setPay] = useState<any>(null); const [amt, setAmt] = useState("");
  const key = useMemo(() => (pay ? crypto.randomUUID() : ""), [pay]);
  const loadB = () => api<any[]>("booklets").then(setBs).catch(() => {}); const loadO = (s = sid) => s ? api<any[]>(`students/${s}/booklet-orders`).then(setOs) : setOs([]);
  useEffect(() => { loadB(); api<any>("students?limit=100").then(r => setSts(r.items)).catch(() => {}); }, []); useEffect(() => { loadO(); }, [sid]);
  const run = async (f: () => Promise<any>, ok: string) => { setMsg(""); try { await f(); setMsg(ok); loadB(); loadO(); } catch (e) { setMsg(e instanceof ApiErr ? e.message : "حدث خطأ"); } };
  return (<Shell title="المذكرات">{() => (<div className="space-y-4">
    <form className="card grid gap-3 sm:grid-cols-4" onSubmit={e => { e.preventDefault(); const f = new FormData(e.currentTarget); const form = e.currentTarget; run(async () => { await api("booklets", { method: "POST", body: { title: f.get("t"), price_piasters: Math.round(Number(f.get("p")) * 100), ...(f.get("q") ? { stock_qty: Number(f.get("q")) } : {}) } }); form.reset(); }, "تمت إضافة المذكرة"); }}>
      <div className="sm:col-span-2"><label className="label">اسم المذكرة</label><input name="t" required maxLength={160} className="input" /></div><div><label className="label">السعر (جنيه)</label><input name="p" required type="number" min="0" step="0.01" dir="ltr" className="input" /></div>
      <div><label className="label">المخزون (اختياري)</label><input name="q" type="number" min="0" dir="ltr" className="input" /></div><button className="btn sm:col-span-4">إضافة مذكرة</button></form>
    {msg && <p role="status" className="text-muted">{msg}</p>}
    <ul className="space-y-2">{bs.map(b => <li key={b.id} className="card flex flex-wrap justify-between gap-2"><span><b>{b.title}</b> · {egp(b.price_piasters)}{b.stock_tracked && <span className="text-sm text-muted"> · متبقي {b.stock_qty}</span>}</span>
      {sid && <button className="btn min-h-0 py-2 px-4" onClick={() => run(() => api(`booklets/${b.id}/orders`, { method: "POST", body: { student_id: sid } }), "تم تسجيل الطلب")}>طلب للطالب المختار</button>}</li>)}</ul>
    <div className="card"><label className="label">الطالب</label><select className="input" value={sid} onChange={e => setSid(e.target.value)}><option value="">اختر طالباً</option>{sts.map(s => <option key={s.id} value={s.id}>{s.full_name}</option>)}</select>
      <ul className="mt-3 space-y-2">{os.map(o => <li key={o.id} className="flex flex-wrap items-center justify-between gap-2 text-sm"><span><b>{o.title}</b> · {egp(o.price_piasters)} · مدفوع {egp(o.paid_piasters)} · {o.delivery_status === "delivered" ? "تم الاستلام" : "لم تُستلم"}</span>
        <span className="flex gap-2"><button className="underline" onClick={() => run(() => api(`booklet-orders/${o.id}/delivery`, { method: "POST", body: { delivered: o.delivery_status !== "delivered" } }), "تم التحديث")}>{o.delivery_status === "delivered" ? "إلغاء الاستلام" : "تسجيل استلام"}</button>
        {o.price_piasters - o.paid_piasters > 0 && <button className="underline" onClick={() => { setPay(o); setAmt(String((o.price_piasters - o.paid_piasters) / 100)); }}>تحصيل</button>}</span></li>)}</ul>
      {pay && <form className="mt-3 grid gap-2 sm:grid-cols-3" onSubmit={e => { e.preventDefault(); const c = Math.round(Number(amt) * 100); run(async () => { await api("payments", { method: "POST", body: { student_id: sid, method: "cash", amount_piasters: c, allocations: [{ booklet_order_id: pay.id, amount_piasters: c }], idempotency_key: key } }); setPay(null); }, "تم التحصيل"); }}>
        <input type="number" step="0.01" min="0.01" max={(pay.price_piasters - pay.paid_piasters) / 100} dir="ltr" className="input" value={amt} onChange={e => setAmt(e.target.value)} /><button className="btn">تأكيد التحصيل</button><button type="button" className="btn-ghost" onClick={() => setPay(null)}>إلغاء</button></form>}</div></div>)}</Shell>);
}
