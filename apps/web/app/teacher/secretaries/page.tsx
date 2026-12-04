"use client";
import { useEffect, useState } from "react"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api"; import { MessageCircle } from "lucide-react";
const PERMS: Record<string, string> = { "groups.create": "إنشاء/تعديل المجموعات", "students.edit": "تعديل بيانات الطلاب", "prices.edit": "تعديل الأسعار", "discounts.apply": "تطبيق خصومات", "grades.view": "عرض الدرجات", "reports.view": "عرض التقارير", "attendance.correct": "تصحيح الحضور" };
export default function Page() {
  const [list, setList] = useState<any[] | null>(null); const [f, setF] = useState({ full_name: "", phone: "", permissions: [] as string[] }); const [msg, setMsg] = useState(""); const [link, setLink] = useState("");
  const load = () => api<any[]>("secretaries").then(setList); useEffect(() => { load(); }, []);
  const toggle = (p: string) => setF({ ...f, permissions: f.permissions.includes(p) ? f.permissions.filter(x => x !== p) : [...f.permissions, p] });
  return (<Shell title="السكرتارية">{() => (<div className="space-y-4">
    <form className="card space-y-3" onSubmit={async e => { e.preventDefault(); setMsg(""); setLink(""); try { const d = await api<any>("secretaries", { method: "POST", body: f }); setLink(d.delivery.wa_link); setF({ full_name: "", phone: "", permissions: [] }); load(); } catch (er) { setMsg(er instanceof ApiErr ? er.message : "حدث خطأ"); } }}>
      <h2 className="font-extrabold">دعوة سكرتير</h2>
      <div className="grid gap-3 sm:grid-cols-2"><div><label className="label">الاسم</label><input required className="input" value={f.full_name} onChange={e => setF({ ...f, full_name: e.target.value })} /></div>
        <div><label className="label">موبايل</label><input required dir="ltr" inputMode="tel" className="input text-start" value={f.phone} onChange={e => setF({ ...f, phone: e.target.value })} /></div></div>
      <fieldset><legend className="label">صلاحيات إضافية (الافتراضي: بدون)</legend><div className="flex flex-wrap gap-2">{Object.entries(PERMS).map(([k, v]) => <label key={k} className={`px-3 min-h-tap flex items-center gap-2 rounded-control border ${f.permissions.includes(k) ? "border-primary bg-primary/10" : "border-border"}`}><input type="checkbox" checked={f.permissions.includes(k)} onChange={() => toggle(k)} />{v}</label>)}</div></fieldset>
      {msg && <p role="alert" className="err">{msg}</p>}<button className="btn">إنشاء الدعوة</button></form>
    {link && <div className="card border-primary"><p>الدعوة جاهزة. <b>لم تُرسل بعد</b>: افتح واتساب واضغط إرسال.</p><a className="btn mt-3" href={link} target="_blank" rel="noreferrer"><MessageCircle size={18} />فتح واتساب</a></div>}
    {!list ? <p className="text-muted">جارٍ التحميل…</p> : <ul className="space-y-3">{list.map(s => <li key={s.membership_id} className="card flex flex-wrap items-center justify-between gap-3"><div><b>{s.full_name}</b> <span className="num-ltr text-muted text-sm">{s.phone}</span><div className="text-sm text-muted">{s.permissions.length ? s.permissions.map((p: string) => PERMS[p]).join("، ") : "بدون صلاحيات إضافية"}</div></div>
      <button className={s.is_active ? "btn-ghost text-danger" : "btn-ghost"} onClick={async () => { if (!s.is_active || confirm("سيتم إنهاء جلساته فوراً. متابعة؟")) { await api(`secretaries/${s.membership_id}`, { method: "PATCH", body: { is_active: !s.is_active } }); load(); } }}>{s.is_active ? "تعطيل" : "تفعيل"}</button></li>)}</ul>}</div>)}</Shell>);
}
