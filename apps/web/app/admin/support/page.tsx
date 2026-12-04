"use client";
import { useEffect, useState } from "react"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api"; import { egp } from "@/lib/money";
export default function Page() {
  const [rs, setRs] = useState<any[]>([]); const [view, setView] = useState<any>(null); const [msg, setMsg] = useState("");
  const load = () => api<any[]>("admin/support-requests").then(setRs).catch(e => setMsg(e instanceof ApiErr ? e.message : "حدث خطأ")); useEffect(() => { load(); }, []);
  const run = async (f: () => Promise<any>) => { setMsg(""); try { await f(); load(); } catch (e) { setMsg(e instanceof ApiErr ? e.message : "حدث خطأ"); } };
  return (<Shell title="طلبات الدعم">{() => (<div className="space-y-3">{msg && <p role="alert" className="text-danger">{msg}</p>}
    <ul className="space-y-3">{rs.map(r => <li key={r.id} className="card space-y-2"><div className="flex justify-between"><b>{r.subject}</b><span className="text-sm text-muted">{r.status}</span></div><p className="text-sm">{r.body}</p><div className="text-sm text-muted">{r.requester} · {r.tenant_name ?? "—"}</div>
      <div className="flex flex-wrap gap-2 text-sm"><button className="btn-ghost min-h-0 py-1 px-3" onClick={() => run(() => api(`admin/support-requests/${r.id}`, { method: "PATCH", body: { take: true } }))}>استلام</button><button className="btn-ghost min-h-0 py-1 px-3" onClick={() => run(() => api(`admin/support-requests/${r.id}`, { method: "PATCH", body: { status: "closed" } }))}>إغلاق (ينهي أي تصريح)</button>
        <button className="btn-ghost min-h-0 py-1 px-3" onClick={() => run(async () => setView({ id: r.id, k: "students", d: await api(`admin/support-requests/${r.id}/students`) }))}>عرض الطلاب (بتصريح)</button><button className="btn-ghost min-h-0 py-1 px-3" onClick={() => run(async () => setView({ id: r.id, k: "dues", d: await api(`admin/support-requests/${r.id}/dues`) }))}>عرض المستحقات (بتصريح)</button></div>
      {view?.id === r.id && <ul className="text-sm border-t border-border pt-2">{view.k === "students" ? view.d.map((s: any) => <li key={s.id}>{s.code} · {s.full_name}</li>) : view.d.map((c: any) => <li key={c.id}>{c.student_name} · {String(c.period_month).slice(0, 7)} · {egp(c.remaining_piasters)}</li>)}</ul>}</li>)}</ul></div>)}</Shell>);
}
