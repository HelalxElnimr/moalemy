"use client";
import { useEffect, useState } from "react"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api";
export default function Page() {
  const [items, setItems] = useState<any[]>([]); const [next, setNext] = useState<string | null>(null); const [action, setAction] = useState(""); const [err, setErr] = useState("");
  const load = (before?: string) => api<any>(`admin/audit-logs?limit=30${action ? "&action=" + encodeURIComponent(action) : ""}${before ? "&before=" + before : ""}`).then(r => { setItems(before ? [...items, ...r.items] : r.items); setNext(r.next_before); }).catch(e => setErr(e instanceof ApiErr ? e.message : "حدث خطأ"));
  useEffect(() => { load(); }, []);
  return (<Shell title="سجل العمليات">{() => (<div className="space-y-3"><div className="flex gap-2"><input className="input" placeholder="نوع العملية (مثال: admin.)" dir="ltr" value={action} onChange={e => setAction(e.target.value)} /><button className="btn" onClick={() => load()}>تصفية</button></div>{err && <p role="alert" className="text-danger">{err}</p>}
    <ul className="space-y-2 text-sm">{items.map(i => <li key={i.id} className="card"><div className="flex justify-between"><b dir="ltr">{i.action}</b><span className="text-muted num-ltr">{String(i.at).slice(0, 19).replace("T", " ")}</span></div><div className="text-muted">{i.actor_name ?? "—"} · {i.actor_role ?? ""}{i.after ? " · " + JSON.stringify(i.after).slice(0, 120) : ""}</div></li>)}</ul>{next && <button className="btn-ghost" onClick={() => load(next)}>عرض المزيد</button>}<p className="text-sm text-muted">السجل لا يمكن تعديله أو حذفه.</p></div>)}</Shell>);
}
