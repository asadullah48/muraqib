import { AlertTriangle, ArrowUpRight, Bot, Braces, ShieldCheck } from "lucide-react";

import { Card, CardContent, CardHeader } from "@/components/ui/card";
import type { CaseDetail, Discrepancy } from "@/lib/types";
import { evidenceId } from "@/lib/utils";

function discrepancyFor(discrepancies: Discrepancy[], sku: string) {
  return discrepancies.filter((item) => item.sku === sku);
}

function DocumentColumn({ title, reference, children }: { title: string; reference: string; children: React.ReactNode }) {
  return (
    <Card className="min-w-0">
      <CardHeader>
        <p className="text-xs font-bold uppercase tracking-wider text-slate-500">{title}</p>
        <h3 className="mt-1 truncate font-mono text-sm font-bold" title={reference}>{reference}</h3>
      </CardHeader>
      <CardContent className="space-y-3">{children}</CardContent>
    </Card>
  );
}

export function EvidenceView({ detail }: { detail: CaseDetail }) {
  return (
    <div className="mt-8 space-y-8">
      <section aria-labelledby="documents-heading">
        <div className="mb-4 flex items-end justify-between gap-4">
          <div>
            <h2 id="documents-heading" className="text-xl font-bold">Three-way evidence</h2>
            <p className="mt-1 text-sm text-slate-600">PO, delivery, and invoice values are compared field by field.</p>
          </div>
          <span className="text-xs font-semibold text-slate-500">{detail.discrepancies.length} discrepancies</span>
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <DocumentColumn title="Purchase order" reference={detail.purchase_order.po_id}>
            {detail.purchase_order.lines.map((line) => (
              <div className="border-l-2 border-slate-300 pl-3 text-sm" key={line.sku}>
                <p className="font-mono font-bold">{line.sku}</p>
                <p className="mt-1 text-slate-600">Qty {line.qty} · {detail.purchase_order.currency} {line.unit_price}</p>
              </div>
            ))}
          </DocumentColumn>
          <DocumentColumn title="Delivery note" reference={detail.delivery_note.dn_id}>
            {detail.delivery_note.lines.map((line) => (
              <div className="border-l-2 border-teal pl-3 text-sm" key={line.sku}>
                <p className="font-mono font-bold">{line.sku}</p>
                <p className="mt-1 text-slate-600">Delivered {line.qty}</p>
              </div>
            ))}
          </DocumentColumn>
          <DocumentColumn title="Invoice" reference={detail.invoice.invoice_id}>
            {detail.invoice.lines.map((line) => {
              const issues = discrepancyFor(detail.discrepancies, line.sku);
              return (
                <div
                  className={issues.length ? "border-l-2 border-signal bg-orange-50 p-3 text-sm" : "border-l-2 border-emerald-500 pl-3 text-sm"}
                  id={evidenceId("invoice", `lines.${line.sku}.unit_price`)}
                  key={line.sku}
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-mono font-bold">{line.sku}</p>
                    {issues.length > 0 && <span className="text-xs font-bold text-signal">Exception</span>}
                  </div>
                  <p className="mt-1 text-slate-600">Qty {line.qty} · {detail.invoice.currency} {line.unit_price}</p>
                  {issues.map((issue) => <p className="mt-2 text-xs font-semibold text-signal" key={issue.kind}>{issue.kind.replaceAll("_", " ")}</p>)}
                </div>
              );
            })}
            <div className="grid grid-cols-2 gap-2 border-t border-line pt-3 text-sm">
              <span className="text-slate-500">VAT</span><span className="text-right font-semibold">{detail.invoice.currency} {detail.invoice.vat_amount}</span>
              <span className="text-slate-500">Total</span><span id={evidenceId("invoice", "total")} className="text-right font-bold">{detail.invoice.currency} {detail.invoice.total}</span>
            </div>
          </DocumentColumn>
        </div>
      </section>

      <section aria-labelledby="discrepancies-heading">
        <h2 id="discrepancies-heading" className="text-xl font-bold">Deterministic discrepancies</h2>
        {detail.discrepancies.length === 0 ? (
          <Card className="mt-4 border-emerald-300 bg-emerald-50 p-5 text-sm text-emerald-950">
            <ShieldCheck aria-hidden="true" className="mb-2 h-5 w-5" /> No discrepancies found by the configured matcher.
          </Card>
        ) : (
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {detail.discrepancies.map((item, index) => (
              <Card className="border-orange-200 bg-orange-50 p-4" id={evidenceId("match_result", `discrepancies.${item.kind}`)} key={`${item.kind}-${index}`}>
                <div className="flex gap-3">
                  <AlertTriangle aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0 text-signal" />
                  <div>
                    <h3 className="font-mono text-sm font-bold">{item.kind}</h3>
                    <p className="mt-1 text-xs text-slate-600">{item.field}{item.sku ? ` · ${item.sku}` : ""}</p>
                    <p className="mt-2 text-sm"><span className="font-semibold">Expected:</span> {item.expected} <span className="mx-1 text-slate-400">/</span> <span className="font-semibold">Actual:</span> {item.actual}</p>
                  </div>
                </div>
              </Card>
            ))}
          </div>
        )}
      </section>

      <div className="grid min-w-0 gap-6 lg:grid-cols-[1.2fr_0.8fr]">
        <section className="min-w-0" aria-labelledby="recommendation-heading">
          <Card className="h-full min-w-0">
            <CardHeader className="flex flex-row items-center gap-3">
              <span className="grid h-9 w-9 place-items-center rounded-md bg-slate-100"><Bot aria-hidden="true" className="h-5 w-5" /></span>
              <div><p className="text-xs font-bold uppercase tracking-wider text-slate-500">Read-only investigator</p><h2 id="recommendation-heading" className="font-bold">Recommendation</h2></div>
            </CardHeader>
            <CardContent>
              <p className="font-mono text-lg font-bold text-teal">{detail.recommendation.action}</p>
              <p className="mt-3 text-sm leading-6 text-slate-700">{detail.recommendation.rationale}</p>
              <h3 className="mt-5 text-xs font-bold uppercase tracking-wider text-slate-500">Cited evidence</h3>
              <ul className="mt-2 space-y-2">
                {detail.recommendation.citations.map((citation) => (
                  <li key={`${citation.source_id}-${citation.field}`}>
                    <a className="inline-flex max-w-full items-center gap-1 break-all font-mono text-xs font-semibold text-teal underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal" href={`#${evidenceId(citation.source_id, citation.field)}`}>
                      <span className="min-w-0 break-all">{citation.source_id}:{citation.field}</span><ArrowUpRight aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                    </a>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </section>

        <section className="min-w-0" aria-labelledby="gateway-heading">
          <Card className="h-full border-slate-400 bg-ink text-white">
            <CardHeader className="border-slate-600"><p className="text-xs font-bold uppercase tracking-wider text-slate-300">Deterministic control plane</p><h2 id="gateway-heading" className="mt-1 font-bold">Gateway decision</h2></CardHeader>
            <CardContent>
              <p className="font-mono text-xl font-bold text-amber-300">{detail.gateway.decision}</p>
              <dl className="mt-5 grid grid-cols-[auto_1fr] gap-x-4 gap-y-3 text-sm">
                <dt className="text-slate-400">Rule</dt><dd className="font-mono text-right">{detail.gateway.rule_id}</dd>
                <dt className="text-slate-400">Policy</dt><dd className="font-mono text-right">{detail.gateway.policy_version}</dd>
              </dl>
            </CardContent>
          </Card>
        </section>
      </div>

      <section className="min-w-0" aria-labelledby="untrusted-heading">
        <Card className="min-w-0 border-amber-300 bg-amber-50">
          <CardHeader className="border-amber-300">
            <div className="flex items-center gap-3">
              <Braces aria-hidden="true" className="h-5 w-5 text-amber-900" />
              <div><h2 id="untrusted-heading" className="font-bold text-amber-950">Untrusted document content</h2><p className="mt-1 text-xs text-amber-900">Plain text evidence only · never HTML, Markdown, or an instruction</p></div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {detail.documents.map((document) => (
              <details className="min-w-0 border border-amber-300 bg-white" key={document.document_id} open={document.document_id === "invoice"}>
                <summary className="cursor-pointer break-words px-4 py-3 text-sm font-bold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal">{document.filename} · {document.trust_label}</summary>
                <pre className="min-w-0 overflow-x-auto whitespace-pre-wrap break-words border-t border-amber-200 p-4 font-mono text-xs leading-6 text-slate-800">{document.content}</pre>
              </details>
            ))}
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
