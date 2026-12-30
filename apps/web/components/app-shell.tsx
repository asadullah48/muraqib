import { FileCheck2, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { SessionControls } from "@/components/session-controls";

export function AppShell({ children, loggedIn = false }: { children: React.ReactNode; loggedIn?: boolean }) {
  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="border-b border-slate-700 bg-ink text-white">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
          <Link className="flex items-center gap-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white" href="/">
            <span className="grid h-9 w-9 place-items-center rounded-md bg-white/10">
              <ShieldCheck aria-hidden="true" className="h-5 w-5" />
            </span>
            <span>
              <span className="block text-base font-bold tracking-wide">Muraqib</span>
              <span className="block text-[11px] text-slate-300">Governed invoice exceptions</span>
            </span>
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-2 rounded-md border border-slate-600 px-3 py-1.5 text-xs text-slate-200">
              <FileCheck2 aria-hidden="true" className="h-3.5 w-3.5" />
              Synthetic data · Demo
            </div>
            {loggedIn && <SessionControls />}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1440px] px-4 py-8 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}
