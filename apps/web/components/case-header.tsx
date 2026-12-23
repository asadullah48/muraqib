import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import { StatusBadge } from "@/components/status-badge";
import type { CaseDetail } from "@/lib/types";

export function CaseHeader({ detail }: { detail: CaseDetail }) {
  return (
    <header>
      <Link className="inline-flex items-center gap-1 text-sm font-semibold text-slate-600 underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal" href="/">
        <ArrowLeft aria-hidden="true" className="h-4 w-4" /> Back to queue
      </Link>
      <div className="mt-5 flex flex-col justify-between gap-4 md:flex-row md:items-end">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-teal">{detail.case_id}</p>
          <h1 className="mt-2 text-3xl font-bold tracking-tight">{detail.invoice_id}</h1>
          <p className="mt-2 text-sm text-slate-600">{detail.vendor} · {detail.currency} {detail.amount}</p>
        </div>
        <StatusBadge status={detail.status} />
      </div>
    </header>
  );
}
