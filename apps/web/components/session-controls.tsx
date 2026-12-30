"use client";

import { LogOut, RotateCcw } from "lucide-react";
import { useState } from "react";

const style = "inline-flex items-center gap-1.5 rounded-md border border-slate-600 px-3 py-1.5 text-xs text-slate-200 hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white disabled:opacity-50";

export function SessionControls() {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function send(url: string, method: "POST" | "DELETE", next: string) {
    setBusy(true);
    setFailed(false);
    try {
      const response = await fetch(url, { method });
      // 401 means the login already ended; the next page shows the login form.
      if (response.ok || response.status === 401) {
        window.location.assign(next);
        return;
      }
    } catch {
      // Shown below.
    }
    setFailed(true);
    setBusy(false);
  }

  return (
    <>
      <button className={style} disabled={busy} onClick={() => send("/api/session/reset", "POST", "/")} type="button">
        <RotateCcw aria-hidden="true" className="h-3.5 w-3.5" /> Reset demo
      </button>
      <button className={style} disabled={busy} onClick={() => send("/api/session", "DELETE", "/login")} type="button">
        <LogOut aria-hidden="true" className="h-3.5 w-3.5" /> Log out
      </button>
      {failed && <span className="text-xs text-amber-200" role="alert">That did not work. Please try again.</span>}
    </>
  );
}
