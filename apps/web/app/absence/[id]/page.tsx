"use client";
import { use, useEffect, useState } from "react"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api"; import { Phone, MessageCircle } from "lucide-react";
const OUT: Record<string, string> = { informed: "تم إبلاغه", no_answer: "لم يرد", phone_unavailable: "الهاتف غير متاح", will_call_later: "سيتصل لاحقاً", excused: "غياب بعذر", not_followed: "لم تتم المتابعة" };
export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params); const [l, setL] = useState<any[] | null>(null); const [msg, setMsg] = useState(""); const [open, setOpen] = useState<string | null>(null); const [method, setMethod] = useState("call"); const [outcome, setOutcome] = useState("informed"); const [note, setNote] = useState("");
  const load = () => api<any[]>(`sessions/${id}/absentees`).then(setL).catch(e => setMsg(e instanceof ApiErr ? e.message : "حدث خطأ")); useEffect(() => { load(); }, [id]); // eslint-disable-line
  return (<Shell title="متابعة الغياب">{() => (<div className="space-y-3">{msg && <p role="alert" className="err text-base">{msg}</p>}
    {l && l.length === 0 && <p className="text-success font-bold">لا يوجد غياب في هذه الحصة.</p>}
    {l?.map(s => <div key={s.student_id} className="card space-y-3"><div className="flex flex-wrap items-center justify-between gap-3"><div><b>{s.full_name}</b><div className="text-sm text-muted">{s.last_outcome ? `${OUT[s.last_outcome]} · ${s.attempts} محاولة` : "لم تتم متابعته"}</div></div>
      <div className="flex gap-2"><a className="btn-ghost min-h-0 py-2 px-3" href={`tel:${s.parent_phone_e164}`} aria-label="اتصال"><Phone size={18} /></a><a className="btn-ghost min-h-0 py-2 px-3" target="_blank" rel="noreferrer" href={`https://wa.me/${s.parent_phone_e164.replace("+", "")}`} aria-label="واتساب"><MessageCircle size={18} /></a>
        <button className="btn min-h-0 py-2 px-4" onClick={() => setOpen(open === s.student_id ? null : s.student_id)}>تسجيل نتيجة</button></div></div>
      {open === s.student_id && <div className="grid gap-3 sm:grid-cols-3"><select className="input" value={method} onChange={e => setMethod(e.target.value)}><option value="call">مكالمة</option><option value="whatsapp">واتساب</option><option value="other">أخرى</option></select>
        <select className="input" value={outcome} onChange={e => setOutcome(e.target.value)}>{Object.entries(OUT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select><input className="input" placeholder="ملاحظة" value={note} onChange={e => setNote(e.target.value)} />
        <button className="btn sm:col-span-3" onClick={async () => { await api(`sessions/${id}/absentees/${s.student_id}/follow-ups`, { method: "POST", body: { method, outcome, note } }); setOpen(null); setNote(""); load(); }}>حفظ</button></div>}</div>)}</div>)}</Shell>);
}
