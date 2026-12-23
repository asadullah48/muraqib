"""FastAPI boundary for the synthetic AP prototype.

There is deliberately no raw AP write route and no route that accepts a proposal,
policy facts or an approval from the caller. The only HTTP operation that can change
AP state is /v1/cases/{case_id}/commit: it sends the server-built proposal, the
server-computed policy context and the server-created approval to CommitGate.
Authentication is outside this local synthetic-data slice: actor_id is trusted.
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .ap_stub import APStub
from .case_service import ApprovalError, CaseNotFoundError, CaseService, StaleEvidenceError
from .commit_gate import CommitGate, Outcome
from .models import ApprovalDecision, ApprovalReason


class _StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CommitResponse(BaseModel):
    outcome: Outcome
    reason: str
    rule_id: str | None = None
    ap_status: str | None = None


class APStatusResponse(BaseModel):
    invoice_id: str
    status: str


class APOperationResponse(BaseModel):
    invoice_id: str
    action: str
    status: str | None


class ApprovalCreateRequest(_StrictRequest):
    """An HTTP approval must be bound to a reviewed evidence snapshot: reason_code, evidence_hash and
    review_id are all required (422 otherwise). Free-text reason is optional extra text."""
    actor_id: str = Field(max_length=64)
    decision: ApprovalDecision
    reason: str | None = Field(default=None, min_length=1, max_length=600)
    ttl_minutes: int = 60
    reason_code: ApprovalReason | None = None
    reason_note: str | None = Field(default=None, max_length=600)
    evidence_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    review_id: str | None = Field(default=None, min_length=1, max_length=64)

    @model_validator(mode="after")
    def _reason_and_evidence(self):
        if self.reason is None and self.reason_code is None:
            raise ValueError("approval needs a reason")
        if self.reason_code is None or self.evidence_hash is None or self.review_id is None:
            raise ValueError("approval needs reviewed evidence: reason_code, evidence_hash and review_id")
        if self.reason_code is ApprovalReason.OTHER and not (self.reason_note or "").strip():
            raise ValueError("OTHER requires a reason_note")
        return self


class ApprovalRevokeRequest(_StrictRequest):
    actor_id: str = Field(max_length=64)


class ReleaseRequest(_StrictRequest):
    actor_id: str = Field(max_length=64)


def create_app(
    gate: CommitGate,
    ap: APStub,
    cases: CaseService | None = None,
    *,
    policy_error: str | None = None,
) -> FastAPI:
    app = FastAPI(title="Muraqib API", version="0.2.0")

    @app.get("/health")
    async def health() -> dict[str, str]:
        if policy_error:
            return {"status": "degraded", "policy": "unavailable", "detail": policy_error}
        return {"status": "ok", "policy": "available"}

    @app.get("/v1/ap/status/{invoice_id}", response_model=APStatusResponse)
    async def get_status(invoice_id: str) -> APStatusResponse:
        status = ap.get_status(invoice_id)
        if status is None:
            raise HTTPException(status_code=404, detail="invoice not found")
        return APStatusResponse(invoice_id=invoice_id, status=status)

    @app.get("/v1/ap/operations/{idempotency_key}", response_model=APOperationResponse)
    async def get_operation(idempotency_key: str) -> APOperationResponse:
        record = ap.lookup(idempotency_key)
        if record is None:
            raise HTTPException(status_code=404, detail="operation not found")
        return APOperationResponse(**record)

    if cases is not None:
        def get_case_or_404(case_id: str) -> dict:
            try:
                return cases.case_detail(case_id)
            except CaseNotFoundError as exc:
                raise HTTPException(status_code=404, detail="case not found") from exc

        @app.get("/v1/cases")
        async def list_cases() -> list[dict]:
            return cases.list_cases()

        @app.get("/v1/cases/{case_id}")
        async def get_case(case_id: str) -> dict:
            return get_case_or_404(case_id)

        @app.post("/v1/cases/{case_id}/approvals")
        async def create_case_approval(case_id: str, request: ApprovalCreateRequest) -> dict:
            try:
                approval = cases.create_approval(
                    case_id,
                    actor_id=request.actor_id,
                    decision=request.decision,
                    reason=request.reason,
                    reason_code=request.reason_code,
                    reason_note=request.reason_note,
                    submitted_evidence_hash=request.evidence_hash,
                    review_id=request.review_id,
                    ttl_minutes=request.ttl_minutes,
                )
            except CaseNotFoundError as exc:
                raise HTTPException(status_code=404, detail="case not found") from exc
            except StaleEvidenceError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except ApprovalError as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            return approval.model_dump(mode="json")

        @app.post("/v1/cases/{case_id}/approvals/revoke")
        async def revoke_case_approval(case_id: str, request: ApprovalRevokeRequest) -> dict:
            try:
                approval = cases.revoke_approval(case_id, actor_id=request.actor_id)
            except CaseNotFoundError as exc:
                raise HTTPException(status_code=404, detail="case not found") from exc
            except ApprovalError as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            return approval.model_dump(mode="json")

        @app.post("/v1/cases/{case_id}/release")
        async def request_case_release(case_id: str, request: ReleaseRequest) -> dict:
            try:
                proposal = cases.request_release(case_id, actor_id=request.actor_id)
            except CaseNotFoundError as exc:
                raise HTTPException(status_code=404, detail="case not found") from exc
            except ApprovalError as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            return {**proposal.model_dump(mode="json"), "proposal_hash": proposal.proposal_hash()}

        @app.post("/v1/cases/{case_id}/commit", response_model=CommitResponse)
        async def commit_case(case_id: str) -> CommitResponse:
            try:
                result = cases.commit(case_id)
            except CaseNotFoundError as exc:
                raise HTTPException(status_code=404, detail="case not found") from exc
            return CommitResponse(
                outcome=result.outcome,
                reason=result.reason,
                rule_id=result.rule_id,
                ap_status=result.ap_status,
            )

        @app.get("/v1/cases/{case_id}/ledger")
        async def case_ledger(case_id: str) -> list[dict]:
            try:
                return cases.ledger_entries(case_id)
            except CaseNotFoundError as exc:
                raise HTTPException(status_code=404, detail="case not found") from exc

        @app.get("/v1/ledger/verify")
        async def verify_ledger() -> dict:
            broken = cases.ledger.verify_chain()
            return {"intact": broken is None, "first_broken_seq": broken}

    return app

