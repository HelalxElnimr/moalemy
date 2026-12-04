"use client";
import { Suspense, useEffect, useState } from "react"; import { useRouter, useSearchParams } from "next/navigation"; import { api, ApiErr, Me } from "@/lib/api";
function Inner() {
  const token = useSearchParams().get("token") ?? ""; const r = useRouter(); const [info, setInfo] = useState<any>(null); const [pw, setPw] = useState(""); const [msg, setMsg] = useState("");
  useEffect(() => { api("auth/invite/" + encodeURIComponent(token)).then(setInfo).catch(() => setMsg("الرابط غير صالح أو منتهي، اطلب رابطاً جديداً")); }, [token]);
  return (<main className="min-h-screen grid place-items-center p-5"><div className="card w-full max-w-md space-y-4"><h1 className="text-xl font-extrabold">قبول الدعوة</h1>
    {info && <p>{info.kind === "parent" ? "أنشئ حسابك لمتابعة ابنك" : "أنشئ حسابك للانضمام كسكرتير"}{info.tenant_name ? ` عند ${info.tenant_name}` : ""}.</p>}
    {info && !info.account_exists && <div><label className="label" htmlFor="pw">كلمة المرور (8 أحرف على الأقل)</label><input id="pw" type="password" dir="ltr" className="input text-start" value={pw} onChange={e => setPw(e.target.value)} autoComplete="new-password" /></div>}
    {info?.account_exists && <p className="text-muted">لديك حساب بالفعل. سجّل الدخول بنفس الرقم أولاً ثم افتح الرابط مرة أخرى.</p>}
    {msg && <p role="alert" className="err text-base">{msg}</p>}
    {info && <button className="btn w-full" onClick={async () => { try { const m = await api<Me>("auth/accept-invite", { method: "POST", body: { token, password: pw || undefined } }); r.replace(m.redirect); } catch (e) { setMsg(e instanceof ApiErr ? e.message : "حدث خطأ"); } }}>إنشاء الحساب</button>}
  </div></main>);
}
export default function Page() { return <Suspense><Inner /></Suspense>; }
