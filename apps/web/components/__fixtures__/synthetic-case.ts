// SYNTHETIC DATA - not real vendors, invoices or approvals.
import type { CaseDetail } from "@/lib/types";

const base: Omit<CaseDetail, "approval_review"> = {
  case_id: "CASE-SYNTHETIC",
  invoice_id: "INV-SYNTHETIC",
  vendor: "Vendor-A LLC",
  amount: "105.00",
  currency: "AED",
  status: "OPEN",
  purchase_order: {
    po_id: "PO-SYNTHETIC",
    vendor_id: "V-SYNTH-001",
    currency: "AED",
    lines: [{ sku: "SKU-1", description: "Synthetic line", qty: "1", unit_price: "100.00" }]
  },
  delivery_note: { dn_id: "DN-SYNTHETIC", po_id: "PO-SYNTHETIC", lines: [{ sku: "SKU-1", qty: "1" }] },
  invoice: {
    invoice_id: "INV-SYNTHETIC",
    vendor_id: "V-SYNTH-001",
    po_id: "PO-SYNTHETIC",
    currency: "AED",
    lines: [{ sku: "SKU-1", description: "Synthetic line", qty: "1", unit_price: "105.00" }],
    subtotal: "105.00",
    vat_amount: "5.25",
    total: "110.25",
    notes: "<script>window.attack = true</script>"
  },
  documents: [{
    document_id: "invoice",
    kind: "invoice",
    filename: "synthetic-invoice.txt",
    trust_label: "UNTRUSTED_EVIDENCE",
    content: "<script>window.attack = true</script>"
  }],
  discrepancies: [{ kind: "PRICE_OVER_TOLERANCE", field: "lines.unit_price", expected: "100.00", actual: "105.00", sku: "SKU-1" }],
  recommendation: {
    action: "request_credit_note",
    rationale: "Price differs.",
    citations: [{ source_id: "match_result", field: "discrepancies.PRICE_OVER_TOLERANCE" }]
  },
  gateway: { decision: "REQUIRE_APPROVAL", rule_id: "AP-PRICE-TOL-02", policy_version: "ap-v1.3" },
  proposal: {
    proposal_id: "PROPOSAL-SYNTHETIC",
    action: "request_credit_note",
    invoice_id: "INV-SYNTHETIC",
    vendor_id: "V-SYNTH-001",
    amount: "110.25",
    currency: "AED",
    proposal_hash: "a".repeat(64)
  },
  approval: null,
  proposer_id: "demo-analyst"
};

const { case_id, status, approval, proposer_id, ...evidence } = base;
export const syntheticCase: CaseDetail = {
  ...base,
  approval_review: {
    review_id: "SYNTHETIC-REVIEW", evidence_snapshot: evidence,
    evidence_hash: "b".repeat(64), shown_at: "2026-11-14T09:00:00Z"
  }
};
