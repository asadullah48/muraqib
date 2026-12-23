export type CaseStatus =
  | "OPEN"
  | "PENDING_APPROVAL"
  | "EXECUTED"
  | "DENIED"
  | "UNRESOLVED";

export interface CaseSummary {
  case_id: string;
  invoice_id: string;
  vendor: string;
  amount: string;
  currency: string;
  status: CaseStatus;
}

export interface LineItem {
  sku: string;
  description: string;
  qty: string;
  unit_price: string;
}

export interface Discrepancy {
  kind: string;
  field: string;
  expected: string;
  actual: string;
  sku: string | null;
}

export type ApprovalReason = "MATCHES_PO" | "PRICE_VARIANCE_ACCEPTED" | "VENDOR_VERIFIED_OFFLINE" | "OTHER";

export type ApprovalEvidenceSnapshot = Pick<CaseDetail,
  "invoice_id" | "vendor" | "amount" | "currency" | "purchase_order" | "delivery_note" |
  "invoice" | "documents" | "discrepancies" | "recommendation" | "gateway" | "proposal"
>;

export interface CaseDetail extends CaseSummary {
  approval_review: {
    review_id: string;
    evidence_snapshot: ApprovalEvidenceSnapshot;
    evidence_hash: string;
    shown_at: string;
  };
  purchase_order: {
    po_id: string;
    vendor_id: string;
    currency: string;
    lines: LineItem[];
  };
  delivery_note: {
    dn_id: string;
    po_id: string;
    lines: Array<{ sku: string; qty: string }>;
  };
  invoice: {
    invoice_id: string;
    vendor_id: string;
    po_id: string;
    currency: string;
    lines: LineItem[];
    subtotal: string;
    vat_amount: string;
    total: string;
    notes: string;
  };
  documents: Array<{
    document_id: string;
    kind: string;
    filename: string;
    trust_label: string;
    content: string;
  }>;
  discrepancies: Discrepancy[];
  recommendation: {
    action: string;
    rationale: string;
    citations: Array<{ source_id: string; field: string }>;
  };
  gateway: {
    decision: "ALLOW" | "REQUIRE_APPROVAL" | "DENY";
    rule_id: string;
    policy_version: string;
  };
  proposal: {
    proposal_id: string;
    action: string;
    invoice_id: string;
    vendor_id: string;
    amount: string;
    currency: string;
    proposal_hash: string;
    expires_at?: string;
  };
  approval: null | {
    proposal_hash: string;
    approver_id: string;
    decision: "APPROVE" | "REJECT";
    approved_at: string;
    expires_at: string;
    revoked_at: string | null;
    reason: string | null;
    // Null on approvals made without a reviewed evidence snapshot (reason-only body).
    evidence_snapshot: ApprovalEvidenceSnapshot | null;
    evidence_hash: string | null;
    reason_code: ApprovalReason | null;
    reason_note: string | null;
    shown_at: string | null;
    decided_at: string | null;
  };
  proposer_id: string;
}

export interface LedgerEntry {
  seq: number;
  ts: string;
  kind: string;
  payload: Record<string, unknown>;
  prev_hash: string;
  hash: string;
}
