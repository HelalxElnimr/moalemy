"use client";
import { useState } from "react"; import { useRouter } from "next/navigation"; import { useForm } from "react-hook-form"; import { z } from "zod"; import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff } from "lucide-react"; import { api, ApiErr, Me } from "@/lib/api";
const schema = z.object({ phone: z.string().regex(/^(\+?20|0)?1[0125]\d{8}$/, "اكتب رقم موبايل مصري صحيح"), password: z.string().min(1, "اكتب كلمة المرور"), totp_code: z.string().optional() });
export default function Login() {
  const r = useRouter(); const [show, setShow] = useState(false); const [msg, setMsg] = useState(""); const [needTotp, setNeedTotp] = useState(false);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  return (
    <main className="min-h-screen grid place-items-center p-5">
      <form className="card w-full max-w-md space-y-4" onSubmit={handleSubmit(async v => {
        setMsg(""); try { const m = await api<Me>("auth/login", { method: "POST", body: { ...v, totp_code: v.totp_code || undefined } }); r.replace(m.redirect); }
        catch (e) { if (e instanceof ApiErr && e.code === "TOTP_REQUIRED") setNeedTotp(true); setMsg(e instanceof Error ? e.message : "حدث خطأ"); } })}>
        <div className="flex flex-col items-center gap-2"><img src="/icon.svg" alt="مُعلّمي" width={72} height={72} /><h1 className="text-2xl font-extrabold">تسجيل الدخول</h1></div>
        <div><label className="label" htmlFor="phone">رقم الموبايل</label><input id="phone" inputMode="tel" autoComplete="username" dir="ltr" className="input text-start" placeholder="01012345678" {...register("phone")} />{errors.phone && <p className="err">{errors.phone.message}</p>}</div>
        <div><label className="label" htmlFor="pw">كلمة المرور</label><div className="relative"><input id="pw" type={show ? "text" : "password"} autoComplete="current-password" dir="ltr" className="input text-start pe-12" {...register("password")} />
          <button type="button" aria-label="إظهار كلمة المرور" onClick={() => setShow(!show)} className="absolute inset-y-0 end-0 px-4 text-muted">{show ? <EyeOff size={20} /> : <Eye size={20} />}</button></div>{errors.password && <p className="err">{errors.password.message}</p>}</div>
        {needTotp && <div><label className="label" htmlFor="totp">كود التحقق الثنائي</label><input id="totp" inputMode="numeric" dir="ltr" className="input text-start" {...register("totp_code")} /></div>}
        {msg && <p role="alert" className="err text-base">{msg}</p>}
        <button className="btn w-full" disabled={isSubmitting}>{isSubmitting ? "جارٍ الدخول…" : "دخول"}</button>
        <p className="text-sm text-muted text-center">نسيت كلمة المرور؟ اطلب كود استرجاع من المعلم عبر واتساب.</p>
      </form>
    </main>);
}
