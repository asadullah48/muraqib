"use client";

import { LogIn } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";

const WAKE_TRIES = 30;
const WAKE_PAUSE_MS = 3000;

async function serverReady() {
  try {
    const response = await fetch("/api/wake", { cache: "no-store" });
    return response.ok && (await response.json()).ready === true;
  } catch {
    return false;
  }
}

export function LoginForm({ ended }: { ended: boolean }) {
  const [server, setServer] = useState<"starting" | "ready" | "down">("starting");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      for (let i = 0; i < WAKE_TRIES && active; i++) {
        if (await serverReady()) {
          if (active) setServer("ready");
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, WAKE_PAUSE_MS));
      }
      if (active) setServer("down");
    })();
    return () => { active = false; };
  }, []);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const response = await fetch("/api/session", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ username, password })
      });
      if (response.ok) {
        // A full page load, so nothing cached from an earlier login is shown.
        window.location.assign("/");
        return;
      }
      setError((await response.json()).detail);
    } catch {
      setError("The demo server did not answer. Please try again.");
    }
    setBusy(false);
  }

  const field = "mt-2 h-10 w-full rounded-md border border-line bg-white px-3 text-sm focus:outline-none focus:ring-2 focus:ring-teal";
  return (
    <Card className="mx-auto max-w-md">
      <CardHeader>
        <h1 className="text-2xl font-bold tracking-tight">Log in to the demo</h1>
        <p className="mt-2 text-sm leading-6 text-slate-600">Use the judge account from the submission form. All data here is synthetic.</p>
      </CardHeader>
      <CardContent>
        {ended && <p className="mb-4 border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">Your last session ended. The demo server may have restarted. Log in again to start with fresh cases.</p>}
        <form onSubmit={submit}>
          <label className="block text-sm font-bold" htmlFor="username">Username</label>
          <input autoCapitalize="none" autoComplete="username" className={field} id="username" maxLength={64} onChange={(event) => setUsername(event.target.value)} required value={username} />
          <label className="mt-4 block text-sm font-bold" htmlFor="password">Password</label>
          <input autoComplete="current-password" className={field} id="password" maxLength={256} onChange={(event) => setPassword(event.target.value)} required type="password" value={password} />
          <Button className="mt-6 w-full" disabled={busy || server !== "ready"} type="submit">
            <LogIn aria-hidden="true" className="h-4 w-4" /> {busy ? "Logging in…" : "Log in"}
          </Button>
        </form>
        <p aria-live="polite" className="mt-3 text-xs leading-5 text-slate-600" role="status">
          {server === "starting" && "Starting the demo server. This can take a minute or two…"}
          {server === "ready" && "Demo server ready."}
          {server === "down" && "The demo server did not start. Please reload this page to try again."}
        </p>
        {error && <p className="mt-3 border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900" role="alert">{error}</p>}
      </CardContent>
    </Card>
  );
}
