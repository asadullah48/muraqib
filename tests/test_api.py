from datetime import timedelta

from fastapi.testclient import TestClient

from muraqib.api import create_app
from muraqib.ap_stub import APStub
from muraqib.commit_gate import CommitGate
from muraqib.ledger import Ledger
from muraqib.case_service import CaseService
from muraqib.demo_cases import build_demo_records

from conftest import T0


def _rig(engine):
    ap = APStub()
    gate = CommitGate(engine, Ledger(), ap, clock=lambda: T0 + timedelta(minutes=5))
    return TestClient(create_app(gate, ap)), ap


def test_api_exposes_no_raw_ap_write_route(engine):
    client, _ = _rig(engine)
    paths = {route.path for route in client.app.routes}
    assert "/v1/actions/commit" not in paths
    assert all("execute" not in path and "pay" not in path for path in paths)


def test_unknown_status_and_operation_return_404(engine):
    client, _ = _rig(engine)
    assert client.get("/v1/ap/status/missing").status_code == 404
    assert client.get("/v1/ap/operations/missing").status_code == 404


def test_invalid_extra_input_is_rejected(engine):
    ledger, ap = Ledger(), APStub()
    gate = CommitGate(engine, ledger, ap, clock=lambda: T0 + timedelta(minutes=5))
    cases = CaseService(build_demo_records(engine.version), gate=gate, ledger=ledger, policy=engine)
    client = TestClient(create_app(gate, ap, cases))
    body = {"actor_id": "demo-manager", "decision": "APPROVE", "reason": "SYNTHETIC", "bypass_policy": True}
    assert client.post("/v1/cases/CASE-CLEAN/approvals", json=body).status_code == 422
    assert ap.write_count == 0
