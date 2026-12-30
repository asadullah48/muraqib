import { API_BASE } from "@/lib/session";

export const dynamic = "force-dynamic";

// Free hosting stops the API when nobody uses it. The login page calls this to start it again.
export async function GET() {
  try {
    const response = await fetch(`${API_BASE}/health`, { cache: "no-store", signal: AbortSignal.timeout(25_000) });
    const body = response.ok ? await response.json() : null;
    return Response.json({ ready: typeof body?.status === "string" });
  } catch {
    return Response.json({ ready: false });
  }
}
