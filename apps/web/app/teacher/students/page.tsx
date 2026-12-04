"use client";
import { useEffect, useState, useCallback } from "react"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api"; import { Search, Plus, QrCode, MessageCircle } from "lucide-react"; import QRCode from "qrcode";
export default function Page() {
  const [q, setQ] = useState(""); const [data, setData] = useState<{ items: any[]; total: number } | null>(null); const [groups, setGroups] = useState<any[]>([]); const [add, setAdd] = useState(false);
  const [f, setF] = useState({ full_name: "", parent_phone: "", group_id: "" }); const [msg, setMsg] = useState(""); const [qr, setQr] = useState<{ name: string; code: string; img: string } | null>(null); const [link, setLink] = useState<{ name: string; url: string } | null>(null);
  const load = useCallback(() => api("students?q=" + encodeURIComponent(q)).then(setData), [q]);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);
  useEffect(() => { api("groups").then(setGroups); }, []);
  return (<Shell title="الطلاب">{() => (<div className="space-y-4">
    <div className="flex gap-3"><div className="relative flex-1"><Search className="absolute top-1/2 -translate-y-1/2 start-3 text-muted" size={18} /><input className="input ps-10" placeholder="ابحث بالاسم أو الكود أو الهاتف" value={q} onChange={e => setQ(e.target.value)} /></div>
      <button className="btn" onClick={() => setAdd(!add)}><Plus size={18} />طالب</button></div>
    {add && <form className="card grid gap-3 sm:grid-cols-3" onSubmit={async e => { e.preventDefault(); setMsg(""); try { await api("students", { method: "POST", body: { full_name: f.full_name, parent_phone: f.parent_phone, group_id: f.group_id || undefined } }); setF({ full_name: "", parent_phone: "", group_id: "" }); setAdd(false); load(); } catch (er) { setMsg(er instanceof ApiErr ? er.message : "حدث خطأ"); } }}>
      <div><label className="label">اسم الطالب</label><input required className="input" value={f.full_name} onChange={e => setF({ ...f, full_name: e.target.value })} /></div>
      <div><label className="label">موبايل ولي الأمر</label><input required dir="ltr" inputMode="tel" className="input text-start" placeholder="01012345678" value={f.parent_phone} onChange={e => setF({ ...f, parent_phone: e.target.value })} /></div>
      <div><label className="label">المجموعة</label><select className="input" value={f.group_id} onChange={e => setF({ ...f, group_id: e.target.value })}><option value="">بدون</option>{groups.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}</select></div>
      {msg && <p role="alert" className="err sm:col-span-3">{msg}</p>}<button className="btn sm:col-span-3">حفظ</button></form>}
    {link && <div className="card border-primary"><p>الدعوة جاهزة لـ {link.name}. <b>لم تُرسل بعد</b>: افتح الرابط من واتساب الخاص بك واضغط إرسال.</p><a className="btn mt-3" href={link.url} target="_blank" rel="noreferrer"><MessageCircle size={18} />فتح واتساب</a></div>}
    {qr && <div className="card text-center space-y-2 border-primary"><b>{qr.name}</b> <span className="num-ltr text-muted">{qr.code}</span><img src={qr.img} alt="QR" className="mx-auto" width={280} height={280} /><p className="text-sm text-muted">الكود يظهر مرة واحدة فقط. اطبعه الآن، وإصدار كود جديد يلغي القديم.</p><div className="flex gap-2 justify-center print:hidden"><button className="btn" onClick={() => window.print()}>طباعة</button><button className="btn-ghost" onClick={() => setQr(null)}>إغلاق</button></div></div>}
    {!data ? <p className="text-muted">جارٍ التحميل…</p> : data.items.length === 0 ? <p className="text-muted">لا يوجد طلاب.</p> :
      <ul className="space-y-3">{data.items.map(s => <li key={s.id} className="card flex flex-wrap items-center justify-between gap-3"><div><b>{s.full_name}</b><div className="text-sm text-muted"><span className="num-ltr">{s.code}</span> · <span className="num-ltr">{s.parent_phone_e164}</span></div></div>
        <div className="flex gap-2"><button className="btn-ghost min-h-0 py-2 px-3 text-sm" onClick={async () => { const d = await api<any>(`students/${s.id}/parent-invites`, { method: "POST" }); setLink({ name: s.full_name, url: d.delivery.wa_link }); }}><MessageCircle size={16} />دعوة ولي الأمر</button>
          <button className="btn-ghost min-h-0 py-2 px-3 text-sm" onClick={async () => { const d = await api<any>(`students/${s.id}/qr`, { method: "POST" }); setQr({ name: s.full_name, code: s.code, img: await QRCode.toDataURL("mq1." + d.qr_token, { width: 280, margin: 2 }) }); }}><QrCode size={16} />QR</button></div></li>)}</ul>}
    {data && <p className="text-sm text-muted">الإجمالي: {data.total}</p>}</div>)}</Shell>);
}
