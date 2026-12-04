"use client";
import { useEffect, useState } from "react"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api";
export default function Page() {
  const [st, setSt] = useState<any>(null); const [ts, setTs] = useState<any[]>([]); const [us, setUs] = useState<any[]>([]); const [q, setQ] = useState(""); const [msg, setMsg] = useState(""); const [err, setErr] = useState<Record<string, string>>({});
  const e = (k: string) => (x: any) => setErr(p => ({ ...p, [k]: x instanceof ApiErr ? x.message : "حدث خطأ" }));
  const loadT = () => api<any[]>("admin/teachers/list").then(setTs).catch(e("t")); const find = () => api<any[]>(`admin/users?q=${encodeURIComponent(q)}`).then(setUs).catch(e("u"));
  useEffect(() => { api("admin/stats").then(setSt).catch(e("s")); loadT(); }, []);
  const toggle = async (u: any) => { const reason = window.prompt(u.is_active ? "سبب التعطيل" : "سبب التفعيل"); if (!reason) return; try { await api(`admin/users/${u.id}/status`, { method: "POST", body: { is_active: !u.is_active, reason } }); setMsg("تم"); find(); loadT(); } catch (x) { setMsg(x instanceof ApiErr ? x.message : "حدث خطأ"); } };
  return (<Shell title="لوحة الإدارة">{() => (<div className="space-y-4">
    {err.s ? <p className="text-muted">{err.s}</p> : st && <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">{[["معلمون", st.teachers], ["نشطون", st.active_teachers], ["طلاب", st.students], ["سكرتارية", st.secretaries], ["أولياء أمور", st.parents], ["دعم مفتوح", st.open_support_requests], ["جدد (30 يوم)", st.new_teachers_30d]].map(([k, v]: any) => <div key={k} className="card text-center"><div className="text-sm text-muted">{k}</div><b className="text-xl num-ltr">{v}</b></div>)}</div>}
    <p className="text-sm text-muted">الأرقام عددية فقط. لا يظهر أي اسم طالب أو مبلغ إلا بتصريح دعم من المعلم.</p>
    <div className="card"><b>البحث عن مستخدم</b><div className="flex gap-2 mt-2"><input className="input" placeholder="الاسم أو رقم الهاتف" value={q} onChange={x => setQ(x.target.value)} /><button className="btn" onClick={find}>بحث</button></div>{err.u && <p className="text-danger text-sm mt-2">{err.u}</p>}
      <ul className="mt-3 space-y-2 text-sm">{us.map(u => <li key={u.id} className="flex justify-between gap-2"><span>{u.full_name} · <span className="num-ltr">{u.phone_e164}</span> · {u.roles.join("، ")}</span><button className="underline" onClick={() => toggle(u)}>{u.is_active ? "تعطيل" : "تفعيل"}</button></li>)}</ul></div>
    {msg && <p role="status" className="text-muted">{msg}</p>}
    <div className="card"><b>المعلمون</b><ul className="mt-2 space-y-2 text-sm">{ts.map(t => <li key={t.tenant_id} className="flex justify-between gap-2"><span>{t.full_name} · {t.tenant_name} {!t.is_active && <b className="text-danger">(معطّل)</b>}</span><span className="text-muted">{t.students_count} طالب · {t.secretaries_count} سكرتير</span></li>)}</ul></div></div>)}</Shell>);
}
