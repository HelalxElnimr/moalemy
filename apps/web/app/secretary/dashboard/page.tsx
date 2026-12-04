"use client";
import Shell from "@/components/Shell"; import { SessionsToday } from "../../teacher/dashboard/page";
export default function Page() { return <Shell title="حصص اليوم">{() => <SessionsToday />}</Shell>; }
