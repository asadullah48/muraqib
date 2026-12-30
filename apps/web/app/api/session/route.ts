import { API_BASE, authHeaders, clearSession, saveSession } from "@/lib/session";

export async function POST(request: Request) {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/v1/session`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: await request.text(),
      cache: "no-store"
    });
  } catch {
    return Response.json({ detail: "The demo server did not answer. Please try again." }, { status: 503 });
  }
  if (response.status === 401) {
    return Response.json({ detail: "Wrong username or password." }, { status: 401 });
  }
  if (!response.ok) {
    return Response.json({ detail: `Login failed (${response.status}). Please try again.` }, { status: 502 });
  }
  const { token, expires_in } = await response.json();
  await saveSession(token, expires_in);
  return Response.json({ ok: true });
}

export async function DELETE() {
  try {
    await fetch(`${API_BASE}/v1/session`, { method: "DELETE", headers: await authHeaders(), cache: "no-store" });
  } catch {
    // The server is asleep or restarting, which already ended the login there.
  }
  await clearSession();
  return Response.json({ ok: true });
}
