"use client";
import { useEffect, useState } from "react"; import Link from "next/link"; import Shell from "@/components/Shell"; import { api } from "@/lib/api"; import { egp } from "@/lib/money"; import { Users, Layers, Wallet, CalendarCheck, CalendarX2, ArrowLeft } from "lucide-react";
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Africa/Cairo" });
const month = () => today().slice(0, 7);
const ST: Record<string, string> = { scheduled: "مجدولة", in_progress: "الحضور مفتوح", attendance_closed: "مغلقة", cancelled: "ملغاة", rescheduled: "مؤجلة" };

function Stat({ icon, label, value, hint, href }: { icon: React.ReactNode; label: string; value: string; hint?: string; href: string }) {
  return (<Link href={href} className="stat group">
    <span className="stat-icon">{icon}</span>
    <span className="min-w-0">
      <span className="stat-label">{label}</span>
      <span className="stat-value block">{value}</span>
      {hint && <span className="text-xs text-muted block mt-0.5">{hint}</span>}
    </span>
  </Link>);
}

function Dash() {
  const [students, setStudents] = useState<any | null>(null);
  const [groups, setGroups] = useState<any[] | null>(null);
  const [dues, setDues] = useState<any[] | null>(null);
  const [sessions, setSessions] = useState<any[] | null>(null);
  useEffect(() => {
    api("students").then(setStudents).catch(() => setStudents({ items: [], total: 0 }));
    api("groups").then(setGroups).catch(() => setGroups([]));
    api("finance/dues?month=" + month()).then(setDues).catch(() => setDues([]));
    api("sessions?date=" + today()).then(setSessions).catch(() => setSessions([]));
  }, []);

  const outstanding = (dues ?? []).reduce((a, r) => a + Math.max(r.remaining_piasters ?? 0, 0), 0);
  const collected = (dues ?? []).reduce((a, r) => a + Math.max(r.paid_piasters ?? 0, 0), 0);
  const todayPresent = (sessions ?? []).reduce((a, s) => a + (s.present_count ?? 0), 0);
  const todaySeats = (sessions ?? []).reduce((a, s) => a + (s.present_count ?? 0) + (s.absent_count ?? 0), 0);

  return (<div className="space-y-6">
    <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
      <Stat href="/teacher/students" icon={<Users size={22} />} label="الطلاب" value={students ? String(students.total ?? students.items?.length ?? 0) : "—"} />
      <Stat href="/teacher/groups" icon={<Layers size={22} />} label="المجموعات" value={groups ? String(groups.length) : "—"} />
      <Stat href="/teacher/payments" icon={<Wallet size={22} />} label="المتبقي هذا الشهر" value={dues ? egp(outstanding) : "—"} hint={dues && collected > 0 ? `محصل ${egp(collected)}` : undefined} />
      <Stat href="/teacher/attendance" icon={<CalendarCheck size={22} />} label="حضور اليوم" value={sessions && sessions.length ? `${todayPresent}/${todaySeats}` : "لا حصص"} hint={sessions && sessions.length ? `${sessions.length} حصة` : undefined} />
    </div>

    <section>
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-lg font-extrabold">حصص اليوم</h2>
        <Link href="/teacher/attendance" className="text-sm font-bold text-primary inline-flex items-center gap-1">كل الحصص <ArrowLeft size={16} /></Link>
      </div>
      {!sessions ? <p className="text-muted text-sm">جارٍ التحميل…</p> : sessions.length === 0 ? (
        <div className="empty">
          <div className="empty-icon"><CalendarX2 size={26} /></div>
          <b className="block text-base">لا توجد حصص مجدولة اليوم</b>
          <p className="text-sm text-muted mt-1">مواعيد الحصص تظهر هنا تلقائيًا حسب جدول كل مجموعة.</p>
          <Link href="/teacher/groups" className="btn-ghost min-h-0 py-2 px-4 text-sm mt-4 inline-flex">مراجعة جدول المجموعات</Link>
        </div>
      ) : (
        <ul className="space-y-3">{sessions.map(x => <li key={x.id}><Link href={`/teacher/attendance/${x.id}`} className="card flex items-center justify-between gap-3 min-h-tap">
          <div className="min-w-0"><b className="block truncate">{x.group_name}</b><div className="text-sm text-muted num-ltr">{new Date(x.starts_at).toLocaleTimeString("ar-EG", { hour: "2-digit", minute: "2-digit", timeZone: "Africa/Cairo" })}</div></div>
          <span className="pill bg-primary/10 text-primary">{ST[x.status]}{x.status === "attendance_closed" ? ` · ${x.present_count}/${x.present_count + x.absent_count}` : ""}</span></Link></li>)}</ul>
      )}
    </section>
  </div>);
}

export default function Page() { return <Shell title="الرئيسية">{() => <Dash />}</Shell>; }
