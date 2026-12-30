"use client";

import { CheckCircle2, Link2, ScanLine, XCircle } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import type { LedgerEntry } from "@/lib/types";

export function AuditView({ caseId, entries, initialVerification }: { caseId: string; entries: LedgerEntry[]; initialVerification: { intact: boolean; first_broken_seq: number | null } }) {
  const [verification, setVerification] = useState(initialVerification);
  const [busy, setBusy] = useState(false);

  async function verify() {
    setBusy(true);
    try {
      const response = await fetch("/api/muraqib/v1/ledger/verify", { cache: "no-store" });
      if (!response.ok) {
        window.location.reload(); // an ended login or stopped server is not a broken chain
        return;
      }
      setVerification(await response.json());
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-8 grid gap-6 xl:grid-cols-[1fr_320px]">
      <section aria-labelledby="ledger-heading">
        <div className="mb-4"><h2 id="ledger-heading" className="text-xl font-bold">Ordered ledger entries</h2><p className="mt-1 text-sm text-slate-600">Case {caseId} · append order is authoritative.</p></div>
        {entries.length === 0 ? (
          <Card className="p-8 text-center text-sm text-slate-600">No ledger entries exist for this case yet.</Card>
        ) : (
          <ol className="space-y-3">
            {entries.map((entry) => (
              <li key={entry.seq}>
                <Card className="grid gap-4 p-4 sm:grid-cols-[64px_140px_1fr]">
                  <div><span className="text-xs font-bold uppercase text-slate-500">Seq</span><p className="mt-1 font-mono text-lg font-bold">{entry.seq}</p></div>
                  <div><span className="text-xs font-bold uppercase text-slate-500">Event</span><p className="mt-1 font-mono text-sm font-bold text-teal">{entry.kind}</p></div>
                  <div className="min-w-0"><span className="text-xs font-bold uppercase text-slate-500">Payload</span><pre className="mt-1 overflow-x-auto whitespace-pre-wrap font-mono text-xs leading-5 text-slate-700">{JSON.stringify(entry.payload, null, 2)}</pre><p className="mt-3 truncate font-mono text-[10px] text-slate-400" title={entry.hash}>{entry.hash}</p></div>
                </Card>
              </li>
            ))}
          </ol>
        )}
      </section>

      <aside aria-labelledby="verify-heading">
        <Card className={verification.intact ? "border-emerald-300 bg-emerald-50" : "border-rose-300 bg-rose-50"}>
          <CardHeader className={verification.intact ? "border-emerald-300" : "border-rose-300"}>
            <div className="flex items-center gap-2"><Link2 aria-hidden="true" className="h-5 w-5" /><h2 id="verify-heading" className="font-bold">Chain verification</h2></div>
          </CardHeader>
          <CardContent>
            <div aria-live="polite" className="flex items-start gap-3" role="status">
              {verification.intact ? <CheckCircle2 aria-hidden="true" className="h-6 w-6 shrink-0 text-emerald-700" /> : <XCircle aria-hidden="true" className="h-6 w-6 shrink-0 text-rose-700" />}
              <div><p className="font-bold">{verification.intact ? "Chain intact" : "Chain broken"}</p><p className="mt-1 text-sm">{verification.intact ? "Every recorded hash links correctly." : `First broken sequence: ${verification.first_broken_seq}`}</p></div>
            </div>
            <Button className="mt-5 w-full" disabled={busy} onClick={verify} variant="outline"><ScanLine aria-hidden="true" className="h-4 w-4" />{busy ? "Verifying…" : "Verify chain"}</Button>
            <p className="mt-3 text-xs leading-5 text-slate-600">Tamper-evident, not immutable. Verification reports the first broken sequence.</p>
          </CardContent>
        </Card>
      </aside>
    </div>
  );
}
