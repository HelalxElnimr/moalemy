"use client";
import { useEffect, useState } from "react"; import Link from "next/link"; import Shell from "@/components/Shell"; import { api } from "@/lib/api";
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Africa/Cairo" });
const ST: Record<string, string> = { scheduled: "مجدولة", in_progress: "الحضور مفتوح", attendance_closed: "مغلقة", cancelled: "ملغاة", rescheduled: "مؤجلة" };
export function SessionsToday() {
  const [s, setS] = useState<any[] | null>(null); useEffect(() => { api("sessions?date=" + today()).then(setS); }, []);
  if (!s) return <p className="text-muted">جارٍ التحميل…</p>;
  if (!s.length) return <p className="text-muted">لا توجد حصص اليوم.</p>;
  return <ul className="space-y-3">{s.map(x => <li key={x.id}><Link href={`/teacher/attendance/${x.id}`} className="card flex items-center justify-between min-h-tap">
    <div><b>{x.group_name}</b><div className="text-sm text-muted num-ltr">{new Date(x.starts_at).toLocaleTimeString("ar-EG", { hour: "2-digit", minute: "2-digit", timeZone: "Africa/Cairo" })}</div></div>
    <span className="rounded-full bg-primary/10 text-primary px-3 py-1 text-sm font-bold">{ST[x.status]}{x.status === "attendance_closed" ? ` · ${x.present_count}/${x.present_count + x.absent_count}` : ""}</span></Link></li>)}</ul>;
}
export default function Page() { return <Shell title="حصص اليوم">{() => <SessionsToday />}</Shell>; }
