"use client";
import { useEffect, useState } from "react"; import { useRouter } from "next/navigation"; import { api, Me, ROLE_AR } from "@/lib/api";
export default function Choose() {
  const r = useRouter(); const [me, setMe] = useState<Me | null>(null);
  useEffect(() => { api<Me>("auth/me").then(setMe).catch(() => r.replace("/login")); }, [r]);
  if (!me) return <div className="p-8 text-muted">جارٍ التحميل…</div>;
  return (<main className="min-h-screen grid place-items-center p-5"><div className="card w-full max-w-md space-y-3"><h1 className="text-xl font-extrabold">اختر الحساب الذي تريد الدخول به</h1>
    {me.contexts.map((c, i) => <button key={i} className="btn-ghost w-full justify-between" onClick={async () => { const d = await api<{ redirect: string }>("auth/context", { method: "POST", body: { role: c.role, tenant_id: c.tenant_id } }); r.replace(d.redirect); }}>
      <span>{ROLE_AR[c.role]}</span><span className="text-muted">{c.tenant_name ?? ""}</span></button>)}</div></main>);
}
