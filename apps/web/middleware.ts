import { NextRequest, NextResponse } from "next/server";

// Proxies /api/* to the Django API project. This lives in middleware instead of a
// next.config rewrite so the upstream request can carry the deployment-protection
// bypass header when the API project is protected with Vercel Authentication.
export function middleware(req: NextRequest) {
  const api = process.env.API_ORIGIN;
  if (!api) return new NextResponse("API_ORIGIN is not set", { status: 500 });

  const target = new URL(req.nextUrl.pathname + req.nextUrl.search, api);
  const headers = new Headers(req.headers);
  const bypass = process.env.VERCEL_AUTOMATION_BYPASS_SECRET;
  if (bypass) headers.set("x-vercel-protection-bypass", bypass);

  return NextResponse.rewrite(target, { request: { headers } });
}

export const config = { matcher: "/api/:path*" };
