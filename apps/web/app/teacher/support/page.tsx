"use client";
import { useEffect, useState } from "react"; import Shell from "@/components/Shell"; import { api, ApiErr } from "@/lib/api";
const SC: Record<string, string> = { read_students: "قائمة الطلاب", read_finance: "المستحقات المالية" };
export default function Page() {
  const [rs, setRs] = useState<any[]>([]); const [msg, setMsg] = useState(""); const load = () => api<any[]>("support/requests").then(setRs); useEffect(() => { load(); }, []);
  const run = async (f: () => Promise<any>, ok: string) => { setMsg(""); try { await f(); setMsg(ok); load(); } catch (e) { setMsg(e instanceof ApiErr ? e.message : "حدث خطأ"); } };
  return (<Shell title="الدعم الفني">{() => (<div className="space-y-4">
    <form className="card space-y-3" onSubmit={e => { e.preventDefault(); const f = new FormData(e.currentTarget); const form = e.currentTarget; run(async () => { await api("support/requests", { method: "POST", body: { subject: f.get("s"), body: f.get("b") } }); form.reset(); }, "تم إرسال الطلب"); }}>
      <div><label className="label">الموضوع</label><input name="s" required maxLength={160} className="input" /></div><div><label className="label">التفاصيل</label><textarea name="b" required maxLength={2000} className="input" rows={3} /></div><button className="btn">إرسال طلب دعم</button>
      <p className="text-sm text-muted">فريق الدعم لا يرى بيانات طلابك أو مدفوعاتك إلا لو أعطيته تصريحاً مؤقتاً من هنا، وتستطيع إلغاءه في أي وقت.</p></form>
    {msg && <p role="status" className="text-muted">{msg}</p>}
    <ul className="space-y-3">{rs.map(r => <li key={r.id} className="card space-y-2"><div className="flex justify-between"><b>{r.subject}</b><span className="text-sm text-muted">{{ open: "مفتوح", in_progress: "قيد المعالجة", closed: "مغلق" }[r.status as string]}</span></div>
      {r.status !== "closed" && <div className="flex flex-wrap gap-2 text-sm">{Object.entries(SC).map(([k, v]) => <button key={k} className="btn-ghost min-h-0 py-1 px-3" onClick={() => run(() => api(`support/requests/${r.id}/grants`, { method: "POST", body: { scope: k, hours: 24 } }), "تم منح التصريح لمدة 24 ساعة")}>السماح بـ{v} (24 ساعة)</button>)}</div>}
      {r.grants.map((g: any) => <div key={g.id} className="flex justify-between text-sm"><span>{SC[g.scope]} · {g.admin_name} · {g.revoked_at ? "ملغى" : "حتى " + String(g.expires_at).slice(0, 16).replace("T", " ")}</span>{!g.revoked_at && <button className="underline text-danger" onClick={() => run(() => api(`support/grants/${g.id}/revoke`, { method: "POST" }), "تم إلغاء التصريح")}>إلغاء</button>}</div>)}</li>)}</ul></div>)}</Shell>);
}
