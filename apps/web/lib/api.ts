export class ApiErr extends Error { constructor(public status: number, public code: string, message: string, public fields?: Record<string, string[]>) { super(message); } }
function cookie(n: string) { return document.cookie.split("; ").find(c => c.startsWith(n + "="))?.split("=")[1]; }
async function csrf() { if (!cookie("mq_csrf")) await fetch("/api/v1/auth/csrf", { credentials: "include" }); return cookie("mq_csrf") ?? ""; }
export async function api<T = any>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = opts.method ?? "GET"; const h: Record<string, string> = {};
  if (opts.body !== undefined) h["Content-Type"] = "application/json";
  if (method !== "GET") h["X-CSRF-Token"] = await csrf();
  const r = await fetch("/api/v1/" + path, { method, headers: h, credentials: "include", body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiErr(r.status, j?.error?.code ?? "ERROR", j?.error?.message_ar ?? "حدث خطأ، حاول مرة أخرى", j?.error?.fields);
  return j.data as T;
}
export type Ctx = { role: string; tenant_id: string | null; tenant_name: string | null };
export type Me = { user: { id: string; full_name: string; phone: string }; contexts: Ctx[]; active_context: Ctx | null; redirect: string };
export const ROLE_AR: Record<string, string> = { teacher: "معلم", secretary: "سكرتير", parent: "ولي أمر", admin: "أدمن", super_admin: "سوبر أدمن" };
