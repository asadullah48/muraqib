import type { NextRequest } from "next/server";

import { proxyPath } from "@/lib/proxy-path";
import { API_BASE, authHeaders } from "@/lib/session";

async function forward(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const path = proxyPath((await context.params).path);
  if (!path) return Response.json({ detail: "not found" }, { status: 404 });
  const target = new URL(path, API_BASE);
  target.search = request.nextUrl.search;
  const body = request.method === "GET" ? undefined : await request.text();
  let response: Response;
  try {
    response = await fetch(target, {
      method: request.method,
      body,
      headers: { ...(await authHeaders()), ...(body ? { "content-type": "application/json" } : {}) },
      cache: "no-store"
    });
  } catch {
    return Response.json({ detail: "The API server did not answer. Please try again." }, { status: 503 });
  }
  return new Response(response.body, {
    status: response.status,
    headers: { "content-type": response.headers.get("content-type") ?? "application/json" }
  });
}

export const GET = forward;
export const POST = forward;
