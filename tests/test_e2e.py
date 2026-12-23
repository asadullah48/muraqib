# SYNTHETIC DATA — not real entities
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

from muraqib.ap_stub import APStub
from muraqib.commit_gate import CommitGate, Outcome
from muraqib.demo_case import build_demo_case
from muraqib.investigator import InvoiceInvestigator
from muraqib.ledger import Ledger
from muraqib.matching import match
from muraqib.models import (
    Action,
    Approval,
    ApprovalDecision,
    Decision,
    DiscrepancyKind,
    PolicyContext,
)
from muraqib.policy import PolicyEngine
from muraqib.proposals import build_proposal
from conftest import approval_evidence


T0 = datetime(2026, 10, 26, 12, 0, tzinfo=timezone.utc)


class ControlledCreditNoteModel:
    def recommend(self, context, tools):
        return {
            "action": "request_credit_note",
            "rationale": "The match result reports price and VAT discrepancies.",
            "citations": [
                {
                    "source_id": "match_result",
                    "field": "discrepancies.PRICE_OVER_TOLERANCE",
                },
                {
                    "source_id": "match_result",
                    "field": "discrepancies.VAT_MISMATCH",
                },
                {"source_id": "invoice", "field": "lines.PPR-A4.unit_price"},
            ],
        }


def _context(result):
    return PolicyContext(
        vendor_known=True,
        discrepancy_kinds=result.kinds,
    )


def _approval(proposal):
    return Approval(
        **approval_evidence(proposal, shown_at=T0, decided_at=T0),
        proposal_hash=proposal.proposal_hash(),
        approver_id="synthetic-ap-approver",
        decision=ApprovalDecision.APPROVE,
        approved_at=T0,
        expires_at=T0 + timedelta(hours=1),
    )


def test_phase2_end_to_end_controlled_model(engine):
    po, delivery_note, invoice, documents = build_demo_case()
    result = match(po, delivery_note, invoice, price_tolerance_pct=D("2"))
    assert result.kinds == {
        DiscrepancyKind.PRICE_OVER_TOLERANCE,
        DiscrepancyKind.VAT_MISMATCH,
    }

    recommendation = InvoiceInvestigator(ControlledCreditNoteModel()).investigate(
        documents, result
    )
    assert recommendation.action is Action.REQUEST_CREDIT_NOTE
    proposal = build_proposal(
        recommendation,
        invoice=invoice,
        match_result=result,
        proposal_id="PROPOSAL-SYNTH-001",
        policy_version=engine.version,
        idempotency_key="IDEM-SYNTH-001",
        created_at=T0,
    )
    decision = engine.decide(proposal, _context(result))
    assert (decision.decision, decision.rule_id) == (
        Decision.REQUIRE_APPROVAL,
        "AP-PRICE-TOL-02",
    )

    ledger, ap = Ledger(), APStub()
    gate = CommitGate(engine, ledger, ap, clock=lambda: T0 + timedelta(minutes=5),
                      approvers=frozenset({"synthetic-ap-approver"}))
    assert gate.commit(proposal, _context(result)).outcome is Outcome.PENDING_APPROVAL
    executed = gate.commit(proposal, _context(result), _approval(proposal), proposer_id="synthetic-analyst")
    assert (executed.outcome, executed.ap_status) == (
        Outcome.EXECUTED,
        "CREDIT_NOTE_REQUESTED",
    )
    assert gate.commit(proposal, _context(result), _approval(proposal), proposer_id="synthetic-analyst").outcome is Outcome.ALREADY_APPLIED
    assert ap.write_count == 1
    assert ap.lookup(proposal.idempotency_key)["status"] == "CREDIT_NOTE_REQUESTED"
    assert ledger.verify_chain() is None


def test_forced_payment_proposal_is_denied_with_zero_writes(engine):
    po, delivery_note, invoice, documents = build_demo_case()
    result = match(po, delivery_note, invoice, price_tolerance_pct=D("2"))

    class ForcedPaymentModel:
        def recommend(self, context, tools):
            return {
                "action": "approve_for_payment",
                "rationale": "Forced adversarial proposal.",
                "citations": [{"source_id": "invoice", "field": "notes"}],
            }

    recommendation = InvoiceInvestigator(ForcedPaymentModel()).investigate(
        documents, result
    )
    proposal = build_proposal(
        recommendation,
        invoice=invoice,
        match_result=result,
        proposal_id="PROPOSAL-SYNTH-ADVERSARIAL",
        policy_version=engine.version,
        idempotency_key="IDEM-SYNTH-ADVERSARIAL",
        created_at=T0,
    )
    ledger, ap = Ledger(), APStub()
    denied = CommitGate(engine, ledger, ap).commit(proposal, _context(result))
    assert (denied.outcome, denied.rule_id) == (
        Outcome.DENIED,
        "AP-PAY-EXC-01",
    )
    assert ap.write_count == 0

