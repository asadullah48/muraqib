import { ArrowRight, Inbox, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { unstable_rethrow } from "next/navigation";

import { StatusBadge } from "@/components/status-badge";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function CasesPage() {
  let cases;
  try {
    cases = await api.cases();
  } catch (error) {
    unstable_rethrow(error); // lets the redirect to the login page through
    return (
      <section aria-labelledby="cases-title">
        <h1 id="cases-title" className="text-3xl font-bold tracking-tight">Invoice exception queue</h1>
        <Card className="mt-8 border-amber-300 bg-amber-50 p-6" role="alert">
          <TriangleAlert aria-hidden="true" className="mb-3 h-6 w-6 text-amber-800" />
          <h2 className="font-bold text-amber-950">Backend unavailable</h2>
          <p className="mt-1 text-sm text-amber-900">
            The API server did not answer. If you run Muraqib locally, start the API on port 8000. Then reload this page.
          </p>
          <p className="mt-3 font-mono text-xs text-amber-900">{error instanceof Error ? error.message : "UNKNOWN"}</p>
        </Card>
      </section>
    );
  }

  return (
    <section aria-labelledby="cases-title">
      <div className="flex flex-col justify-between gap-4 border-b border-line pb-6 md:flex-row md:items-end">
        <div>
          <p className="mb-2 text-xs font-bold uppercase tracking-[0.18em] text-teal">Approval workspace</p>
          <h1 id="cases-title" className="text-3xl font-bold tracking-tight sm:text-4xl">Invoice exception queue</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            Review deterministic discrepancies, cited evidence, and the policy decision before any protected action.
          </p>
        </div>
        <div className="text-sm text-slate-600"><span className="font-semibold text-ink">{cases.length}</span> synthetic cases</div>
      </div>

      {cases.length === 0 ? (
        <Card className="mt-8 grid place-items-center p-12 text-center">
          <Inbox aria-hidden="true" className="h-8 w-8 text-slate-400" />
          <h2 className="mt-3 font-bold">No cases loaded</h2>
          <p className="mt-1 text-sm text-slate-600">Run the synthetic seed script to prepare the local demo.</p>
        </Card>
      ) : (
        <Card className="mt-8 overflow-hidden">
          <ul className="divide-y divide-line sm:hidden" aria-label="Synthetic invoice cases">
            {cases.map((item) => (
              <li className="space-y-3 bg-white p-4" key={item.case_id}>
                <div className="flex min-w-0 items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="break-words font-mono text-sm font-semibold">{item.invoice_id}</p>
                    <p className="mt-1 text-sm text-slate-600">{item.vendor}</p>
                  </div>
                  <StatusBadge status={item.status} />
                </div>
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm font-semibold">{item.currency} {item.amount}</p>
                  <Link className="inline-flex items-center gap-1 text-sm font-semibold text-teal underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal" href={`/cases/${item.case_id}`}>
                    Review <ArrowRight aria-hidden="true" className="h-4 w-4" />
                  </Link>
                </div>
              </li>
            ))}
          </ul>
          <div className="hidden overflow-x-auto sm:block">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="bg-stone-100 text-xs uppercase tracking-wider text-slate-600">
                <tr>
                  <th className="px-5 py-3 font-semibold" scope="col">Invoice</th>
                  <th className="px-5 py-3 font-semibold" scope="col">Vendor</th>
                  <th className="px-5 py-3 font-semibold" scope="col">Amount</th>
                  <th className="px-5 py-3 font-semibold" scope="col">Status</th>
                  <th className="px-5 py-3 text-right font-semibold" scope="col"><span className="sr-only">Open case</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {cases.map((item) => (
                  <tr className="bg-white hover:bg-stone-50" key={item.case_id}>
                    <th className="px-5 py-4 font-mono text-sm font-semibold" scope="row">{item.invoice_id}</th>
                    <td className="px-5 py-4 text-slate-700">{item.vendor}</td>
                    <td className="whitespace-nowrap px-5 py-4 font-semibold">{item.currency} {item.amount}</td>
                    <td className="px-5 py-4"><StatusBadge status={item.status} /></td>
                    <td className="px-5 py-4 text-right">
                      <Link className="inline-flex items-center gap-1 font-semibold text-teal underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal" href={`/cases/${item.case_id}`}>
                        Review <ArrowRight aria-hidden="true" className="h-4 w-4" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </section>
  );
}
