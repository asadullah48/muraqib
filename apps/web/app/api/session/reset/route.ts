import { API_BASE, authHeaders } from "@/lib/session";

export async function POST() {
  try {
    const response = await fetch(`${API_BASE}/v1/session/reset`, {
      method: "POST",
      headers: await authHeaders(),
      cache: "no-store"
    });
    return Response.json({ ok: response.ok }, { status: response.status });
  } catch {
    return Response.json({ ok: false }, { status: 503 });
  }
}
