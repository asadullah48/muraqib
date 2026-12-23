import type { NextRequest } from "next/server";

const API_BASE = process.env.MURAQIB_API_BASE_URL ?? "http://127.0.0.1:8000";

async function forward(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params;
  const target = new URL(`/${path.join("/")}`, API_BASE);
  target.search = request.nextUrl.search;
  const body = request.method === "GET" ? undefined : await request.text();
  const response = await fetch(target, {
    method: request.method,
    body,
    headers: body ? { "content-type": "application/json" } : undefined,
    cache: "no-store"
  });
  return new Response(response.body, {
    status: response.status,
    headers: { "content-type": response.headers.get("content-type") ?? "application/json" }
  });
}

export const GET = forward;
export const POST = forward;
