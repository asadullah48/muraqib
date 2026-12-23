"use client";

import { Ban, Check, KeyRound, RotateCcw, Send } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { EvidenceView } from "@/components/evidence-view";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import type { ApprovalReason, CaseDetail } from "@/lib/types";

export function ApprovalPanel({ detail: serverDetail }: { detail: CaseDetail }) {
  // Render the exact server snapshot whose hash is submitted with the decision.
  const review = serverDetail.approval_review;
  const detail = { ...serverDetail, ...review.evidence_snapshot };
  const router = useRouter();
  const [actorId, setActorId] = useState("demo-manager");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [isError, setIsError] = useState(false);
  const [reasonCode, setReasonCode] = useState<ApprovalReason | "">("");
  const [reasonNote, setReasonNote] = useState("");
  useEffect(() => { setReasonCode(""); setReasonNote(""); setReason(""); }, [review.review_id]);
  const reasonMissing = !reasonCode || (reasonCode === "OTHER" && !reasonNote.trim());
  const approvalBody = (decision: "APPROVE" | "REJECT") => ({
    actor_id: actorId, decision, reason_code: reasonCode,
    reason_note: reasonCode === "OTHER" ? reasonNote : undefined,
    ...(reason.trim() ? { reason } : {}),
    evidence_hash: review.evidence_hash, review_id: review.review_id
  });

  async function post(path: string, body?: Record<string, unknown>) {
    setBusy(true);
    setMessage(null);
    setIsError(false);
    try {
      const response = await fetch(`/api/muraqib${path}`, {
        method: "POST",
        headers: body ? { "content-type": "application/json" } : undefined,
        body: body ? JSON.stringify(body) : undefined
      });
      const result = await response.json();
      if (!response.ok) {
        if (response.status === 409) router.refresh();
        throw new Error(result.detail ?? `Request failed (${response.status})`);
      }
      setMessage(result.outcome ? `${result.outcome}: ${result.reason}` : "Server-side approval state updated.");
      router.refresh();
    } catch (error) {
      setIsError(true);
      setMessage(error instanceof Error ? error.message : "UNKNOWN ERROR");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
    <EvidenceView detail={detail} />
    <div className="mt-8 grid gap-6 lg:grid-cols-[1fr_360px]">
      <section aria-labelledby="proposal-heading">
        <Card>
          <CardHeader>
            <p className="text-xs font-bold uppercase tracking-wider text-teal">Immutable server record</p>
            <h2 id="proposal-heading" className="mt-1 text-xl font-bold">Exact proposal</h2>
            <p className="mt-1 text-sm text-slate-600">The UI displays these values but cannot submit replacements for them.</p>
          </CardHeader>
          <CardContent>
            <dl className="grid gap-x-6 gap-y-5 sm:grid-cols-2">
              <div><dt className="text-xs font-bold uppercase tracking-wider text-slate-500">Action</dt><dd className="mt-1 font-mono font-bold text-teal">{detail.proposal.action}</dd></div>
              <div><dt className="text-xs font-bold uppercase tracking-wider text-slate-500">Amount</dt><dd className="mt-1 text-lg font-bold">{detail.proposal.currency} {detail.proposal.amount}</dd></div>
              <div><dt className="text-xs font-bold uppercase tracking-wider text-slate-500">Vendor</dt><dd className="mt-1 font-mono text-sm">{detail.proposal.vendor_id}</dd></div>
              <div><dt className="text-xs font-bold uppercase tracking-wider text-slate-500">Expiry</dt><dd className="mt-1 text-sm">{detail.approval ? new Date(detail.approval.expires_at).toLocaleString() : "Created server-side with approval"}</dd></div>
              <div className="sm:col-span-2"><dt className="text-xs font-bold uppercase tracking-wider text-slate-500">Proposal hash</dt><dd className="mt-2 break-all border border-line bg-stone-50 p-3 font-mono text-xs leading-5">{detail.proposal.proposal_hash}</dd></div>
            </dl>
          </CardContent>
        </Card>

        {detail.approval && (
          <Card className="mt-5">
            <CardHeader><h2 className="font-bold">Current approval record</h2></CardHeader>
            <CardContent>
              <dl className="grid gap-4 text-sm sm:grid-cols-2">
                <div><dt className="text-slate-500">Decision</dt><dd className="mt-1 font-bold">{detail.approval.decision}</dd></div>
                <div><dt className="text-slate-500">Approver</dt><dd className="mt-1 font-mono">{detail.approval.approver_id}</dd></div>
                <div><dt className="text-slate-500">Reason code</dt><dd className="mt-1">{detail.approval.reason_code}{detail.approval.reason_note ? `: ${detail.approval.reason_note}` : ""}</dd></div>
                <div><dt className="text-slate-500">Evidence shown</dt><dd className="mt-1">{detail.approval.shown_at ? new Date(detail.approval.shown_at).toLocaleString() : "Not recorded"}</dd></div>
                <div><dt className="text-slate-500">Decided</dt><dd className="mt-1">{detail.approval.decided_at ? new Date(detail.approval.decided_at).toLocaleString() : "Not recorded"}</dd></div>
                <div><dt className="text-slate-500">Approved</dt><dd className="mt-1">{new Date(detail.approval.approved_at).toLocaleString()}</dd></div>
                <div><dt className="text-slate-500">Revoked</dt><dd className="mt-1">{detail.approval.revoked_at ? new Date(detail.approval.revoked_at).toLocaleString() : "No"}</dd></div>
                <div className="sm:col-span-2"><dt className="text-slate-500">Reason note</dt><dd className="mt-1 whitespace-pre-wrap">{detail.approval.reason ?? "None recorded"}</dd></div>
              </dl>
            </CardContent>
          </Card>
        )}
      </section>

      <aside aria-labelledby="controls-heading">
        <Card className="border-slate-400">
          <CardHeader className="bg-ink text-white">
            <div className="flex items-center gap-2"><KeyRound aria-hidden="true" className="h-5 w-5" /><h2 id="controls-heading" className="font-bold">Approval controls</h2></div>
            <p className="mt-2 text-xs leading-5 text-slate-300">DEMO ONLY — this selector is not authentication.</p>
          </CardHeader>
          <CardContent>
            <label className="text-sm font-bold" htmlFor="acting-as">Acting as — DEMO ONLY</label>
            <select
              className="mt-2 h-10 w-full rounded-md border border-line bg-white px-3 text-sm focus:outline-none focus:ring-2 focus:ring-teal"
              id="acting-as"
              onChange={(event) => setActorId(event.target.value)}
              value={actorId}
            >
              <option value="demo-analyst">Analyst (proposal owner)</option>
              <option value="demo-manager">Manager (approver)</option>
            </select>
            <p className="mt-2 text-xs leading-5 text-slate-500">The proposer cannot approve their own proposal; the API refuses it.</p>

            <label className="mt-5 block text-sm font-bold" htmlFor="approval-reason">Reason for this decision</label>
            <select id="approval-reason" className="mt-2 h-10 w-full rounded-md border border-line bg-white px-3 text-sm" value={reasonCode} onChange={(event) => setReasonCode(event.target.value as ApprovalReason | "")}>
              <option value="">Choose a reason</option>
              <option value="MATCHES_PO">Matches PO</option>
              <option value="PRICE_VARIANCE_ACCEPTED">Price variance accepted</option>
              <option value="VENDOR_VERIFIED_OFFLINE">Vendor verified offline</option>
              <option value="OTHER">Other</option>
            </select>
            {reasonCode === "OTHER" && <>
              <label className="mt-4 block text-sm font-bold" htmlFor="approval-reason-note">Reason note (required)</label>
              <textarea id="approval-reason-note" className="mt-2 w-full rounded-md border border-line bg-white p-3 text-sm" maxLength={600} value={reasonNote} onChange={(event) => setReasonNote(event.target.value)} />
            </>}
            <label className="mt-4 block text-sm font-bold" htmlFor="approval-reason-text">Additional reason (optional)</label>
            <textarea
              className="mt-2 w-full rounded-md border border-line bg-white p-3 text-sm focus:outline-none focus:ring-2 focus:ring-teal"
              id="approval-reason-text"
              maxLength={600}
              onChange={(event) => setReason(event.target.value)}
              rows={3}
              value={reason}
            />
            <p className="mt-1 text-xs text-slate-500">{reason.length}/600 characters. Stored with the approval and in the ledger.</p>
            <p className="mt-3 text-xs text-slate-500">Review the evidence above before deciding. Changed evidence requires a new review.</p>

            <div className="mt-6 grid grid-cols-2 gap-2">
              <Button disabled={busy || reasonMissing} onClick={() => post(`/v1/cases/${detail.case_id}/approvals`, approvalBody("APPROVE"))}>
                <Check aria-hidden="true" className="h-4 w-4" /> Approve
              </Button>
              <Button disabled={busy || reasonMissing} onClick={() => post(`/v1/cases/${detail.case_id}/approvals`, approvalBody("REJECT"))} variant="outline">
                <Ban aria-hidden="true" className="h-4 w-4" /> Reject
              </Button>
            </div>
            <Button className="mt-3 w-full" disabled={busy || !detail.approval} onClick={() => post(`/v1/cases/${detail.case_id}/commit`)} variant="signal">
              <Send aria-hidden="true" className="h-4 w-4" /> Commit through gateway
            </Button>
            <Button className="mt-3 w-full" disabled={busy || !detail.approval || Boolean(detail.approval.revoked_at)} onClick={() => post(`/v1/cases/${detail.case_id}/approvals/revoke`, { actor_id: actorId })} variant="ghost">
              <RotateCcw aria-hidden="true" className="h-4 w-4" /> Revoke approval
            </Button>
            <div aria-live="polite" className={isError ? "mt-4 border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900" : message ? "mt-4 border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900" : "sr-only"} role={isError ? "alert" : "status"}>
              {message}
            </div>
          </CardContent>
        </Card>
      </aside>
    </div>
    </>
  );
}
