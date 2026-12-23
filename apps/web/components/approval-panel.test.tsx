// SYNTHETIC DATA - no real approvers, invoices or API calls.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApprovalPanel } from "@/components/approval-panel";
import { syntheticCase } from "./__fixtures__/synthetic-case";

const { refresh } = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const request = vi.fn();
beforeEach(() => {
  refresh.mockReset();
  request.mockReset();
  request.mockResolvedValue({ ok: true, json: async () => ({ decision: "APPROVE" }) });
  vi.stubGlobal("fetch", request);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("ApprovalPanel SYNTHETIC evidence review", () => {
  it("renders the reviewed snapshot and requires a reason before deciding", () => {
    render(<ApprovalPanel detail={{
      ...syntheticCase,
      invoice: { ...syntheticCase.invoice, total: "999.00" },
      proposal: { ...syntheticCase.proposal, amount: "999.00" }
    }} />);
    expect(screen.getByRole("heading", { name: "Three-way evidence" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "INV-SYNTHETIC" })).toBeInTheDocument();
    expect(screen.getByText("AP-PRICE-TOL-02")).toBeInTheDocument();
    expect(screen.getByText("PRICE_OVER_TOLERANCE")).toBeInTheDocument();
    expect(screen.queryByText(/999\.00/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Approve$/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /^Reject$/ })).toBeDisabled();
    expect(request).not.toHaveBeenCalled();
  });

  it("submits the selected reason and the hash of the displayed server snapshot", async () => {
    render(<ApprovalPanel detail={syntheticCase} />);
    fireEvent.change(screen.getByLabelText("Reason for this decision"), { target: { value: "MATCHES_PO" } });
    fireEvent.click(screen.getByRole("button", { name: /^Approve$/ }));
    await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
    const [url, options] = request.mock.calls[0];
    expect(url).toBe("/api/muraqib/v1/cases/CASE-SYNTHETIC/approvals");
    expect(JSON.parse(options.body)).toEqual({
      actor_id: "demo-manager", decision: "APPROVE", reason_code: "MATCHES_PO",
      evidence_hash: syntheticCase.approval_review.evidence_hash,
      review_id: syntheticCase.approval_review.review_id
    });
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
  });

  it("requires a nonblank OTHER note for rejection as well as approval", async () => {
    render(<ApprovalPanel detail={syntheticCase} />);
    fireEvent.change(screen.getByLabelText("Reason for this decision"), { target: { value: "OTHER" } });
    const reject = screen.getByRole("button", { name: /^Reject$/ });
    expect(reject).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Reason note (required)"), { target: { value: "   " } });
    expect(reject).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Reason note (required)"), { target: { value: "SYNTHETIC offline check" } });
    fireEvent.click(reject);
    await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
    expect(JSON.parse(request.mock.calls[0][1].body)).toMatchObject({
      decision: "REJECT", reason_code: "OTHER", reason_note: "SYNTHETIC offline check"
    });
  });

  it("shows the stale-evidence error and reloads the current evidence", async () => {
    request.mockResolvedValue({ ok: false, status: 409, json: async () => ({ detail: "Evidence changed; review again" }) });
    render(<ApprovalPanel detail={syntheticCase} />);
    fireEvent.change(screen.getByLabelText("Reason for this decision"), { target: { value: "MATCHES_PO" } });
    fireEvent.click(screen.getByRole("button", { name: /^Approve$/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Evidence changed; review again");
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("requires a fresh reason selection after a new review is shown", () => {
    const view = render(<ApprovalPanel detail={syntheticCase} />);
    fireEvent.change(screen.getByLabelText("Reason for this decision"), { target: { value: "MATCHES_PO" } });
    expect(screen.getByRole("button", { name: /^Approve$/ })).toBeEnabled();
    view.rerender(<ApprovalPanel detail={{ ...syntheticCase, approval_review: {
      ...syntheticCase.approval_review, review_id: "SYNTHETIC-NEW-REVIEW"
    } }} />);
    expect(screen.getByRole("button", { name: /^Approve$/ })).toBeDisabled();
  });
});
