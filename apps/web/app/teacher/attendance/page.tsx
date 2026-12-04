"use client";
import Shell from "@/components/Shell"; import { SessionsToday } from "../dashboard/page";
export default function Page() { return <Shell title="الحضور: حصص اليوم">{() => <SessionsToday />}</Shell>; }
