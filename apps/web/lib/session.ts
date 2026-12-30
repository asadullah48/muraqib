import "server-only";

import { cookies } from "next/headers";

export const API_BASE = process.env.MURAQIB_API_BASE_URL ?? "http://127.0.0.1:8000";

// Holds the hosted demo's login token. The browser's JavaScript cannot read it.
// The local API has no login, so locally this cookie never exists.
const COOKIE = "muraqib_session";

export async function sessionToken(): Promise<string | undefined> {
  return (await cookies()).get(COOKIE)?.value;
}

export async function authHeaders(): Promise<Record<string, string>> {
  const token = await sessionToken();
  return token ? { authorization: `Bearer ${token}` } : {};
}

export async function saveSession(token: string, maxAge: number) {
  (await cookies()).set(COOKIE, token, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge
  });
}

export async function clearSession() {
  (await cookies()).delete(COOKIE);
}
