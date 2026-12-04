"use client";
import Link from "next/link"; import { usePathname, useRouter } from "next/navigation"; import { useEffect, useState } from "react";
import { LayoutDashboard, Users, Layers, CalendarCheck, Wallet, UserCog, LogOut, ClipboardList, BarChart3, BookOpen, LifeBuoy, ShieldCheck, ScrollText, Settings } from "lucide-react";
import { api, Me, ROLE_AR, ApiErr } from "@/lib/api";
const NAV: Record<string, { href: string; label: string; Icon: any }[]> = {
  teacher: [{ href: "/teacher/dashboard", label: "الرئيسية", Icon: LayoutDashboard }, { href: "/teacher/students", label: "الطلاب", Icon: Users }, { href: "/teacher/groups", label: "المجموعات", Icon: Layers }, { href: "/teacher/attendance", label: "الحضور", Icon: CalendarCheck }, { href: "/teacher/payments", label: "الشهرية", Icon: Wallet }, { href: "/teacher/booklets", label: "المذكرات", Icon: BookOpen }, { href: "/teacher/exams", label: "الامتحانات", Icon: ClipboardList }, { href: "/teacher/reports", label: "التقارير", Icon: BarChart3 }, { href: "/teacher/secretaries", label: "السكرتارية", Icon: UserCog }, { href: "/teacher/support", label: "الدعم", Icon: LifeBuoy }],
  secretary: [{ href: "/secretary/dashboard", label: "الرئيسية", Icon: LayoutDashboard }, { href: "/teacher/students", label: "الطلاب", Icon: Users }, { href: "/teacher/attendance", label: "الحضور", Icon: CalendarCheck }, { href: "/teacher/payments", label: "التحصيل", Icon: Wallet }, { href: "/teacher/exams", label: "الامتحانات", Icon: ClipboardList }, { href: "/teacher/reports", label: "التقارير", Icon: BarChart3 }],
  parent: [{ href: "/parent/dashboard", label: "أبنائي", Icon: Users }],
  admin: [{ href: "/admin/dashboard", label: "الرئيسية", Icon: LayoutDashboard }, { href: "/admin/support", label: "الدعم", Icon: LifeBuoy }, { href: "/admin/audit", label: "السجل", Icon: ScrollText }],
  super_admin: [{ href: "/super-admin/dashboard", label: "الرئيسية", Icon: LayoutDashboard }, { href: "/admin/dashboard", label: "الحسابات", Icon: Users }, { href: "/admin/support", label: "الدعم", Icon: LifeBuoy }, { href: "/admin/audit", label: "السجل", Icon: ScrollText }],
};
export function useMe() {
  const [me, setMe] = useState<Me | null>(null); const r = useRouter();
  useEffect(() => { api<Me>("auth/me").then(m => m.active_context ? setMe(m) : r.replace("/choose-context")).catch(e => { if (e instanceof ApiErr && e.status === 401) r.replace("/login"); }); }, [r]);
  return me;
}
export default function Shell({ children, title }: { children: (me: Me) => React.ReactNode; title: string }) {
  const me = useMe(); const path = usePathname(); const r = useRouter();
  if (!me) return <div className="p-8 text-muted">جارٍ التحميل…</div>;
  const role = me.active_context!.role; const nav = NAV[role] ?? [];
  return (
    <div className="min-h-screen lg:flex">
      <aside className="hidden lg:flex w-64 shrink-0 flex-col gap-1 bg-navy text-white p-4 sticky top-0 h-screen overflow-y-auto">
        <div className="flex items-center gap-3 mb-6 px-2"><img src="/icon.svg" alt="" width={36} height={36} /><span className="font-heading text-xl font-extrabold">مُعلّمي</span></div>
        {nav.map(n => <Link key={n.href} href={n.href} className={`flex items-center gap-3 min-h-tap px-4 rounded-control text-sm font-bold transition ${path === n.href ? "bg-primary shadow-2" : "text-white/80 hover:bg-white/10 hover:text-white"}`}><n.Icon size={19} />{n.label}</Link>)}
      </aside>
      <div className="flex-1 pb-24 lg:pb-0">
        <header className="flex items-center justify-between gap-3 px-4 sm:px-6 py-3 bg-surface/95 backdrop-blur border-b border-border sticky top-0 z-20">
          <h1 className="text-lg sm:text-xl font-extrabold">{title}</h1>
          <div className="flex items-center gap-3 text-sm"><span className="text-muted hidden sm:inline">{me.user.full_name} · {ROLE_AR[role]}{me.active_context!.tenant_name ? ` · ${me.active_context!.tenant_name}` : ""}</span>
            {me.contexts.length > 1 && <Link href="/choose-context" className="btn-ghost min-h-0 py-2 px-3 text-sm">تبديل</Link>}
            <button aria-label="خروج" className="btn-ghost min-h-0 py-2 px-3" onClick={async () => { await api("auth/logout", { method: "POST" }); r.replace("/login"); }}><LogOut size={18} /></button></div>
        </header>
        <main className="px-4 sm:px-6 py-6 max-w-6xl mx-auto">{children(me)}</main>
      </div>
      <nav className="lg:hidden fixed bottom-0 inset-x-0 bg-surface border-t border-border flex justify-around">
        {nav.map(n => <Link key={n.href} href={n.href} className={`flex flex-col items-center justify-center min-h-[56px] flex-1 text-xs ${path === n.href ? "text-primary font-bold" : "text-muted"}`}><n.Icon size={22} />{n.label}</Link>)}
      </nav>
    </div>);
}
