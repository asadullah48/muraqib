"""The hosted judge demo: login on the server, one sandbox per login, same gate rules."""
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from muraqib import hosted
from muraqib.hosted import create_hosted_app
from muraqib.main import build_app

PASSWORD = "SYNTHETIC-test-password"
CASE = "CASE-PRICE-VAT-INJECTION"


@pytest.fixture
def client():
    return TestClient(create_hosted_app("judge", PASSWORD))


def _login(client):
    response = client.post("/v1/session", json={"username": "judge", "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def _approve(client, auth, actor):
    review = client.get(f"/v1/cases/{CASE}", headers=auth).json()["approval_review"]
    return client.post(f"/v1/cases/{CASE}/approvals", headers=auth, json={
        "actor_id": actor, "decision": "APPROVE", "reason_code": "MATCHES_PO",
        "evidence_hash": review["evidence_hash"], "review_id": review["review_id"],
    })


def _status(client, auth):
    return {c["case_id"]: c["status"] for c in client.get("/v1/cases", headers=auth).json()}[CASE]


@pytest.mark.parametrize("password", ["", "short", "x" * 15])
def test_refuses_to_start_without_a_strong_password(password):
    with pytest.raises(RuntimeError, match="MURAQIB_JUDGE_PASSWORD"):
        create_hosted_app("judge", password)


def test_module_app_refuses_to_load_without_the_setting():
    code = "import os; os.environ.pop('MURAQIB_JUDGE_PASSWORD', None)\nfrom muraqib.hosted import app"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode != 0
    assert "MURAQIB_JUDGE_PASSWORD" in result.stderr


def test_every_local_route_needs_a_login(client):
    checked = 0
    for route in build_app().routes:
        if route.path == "/health":
            continue
        path = route.path.replace("{case_id}", CASE).replace("{invoice_id}", "X").replace("{idempotency_key}", "X")
        for method in route.methods - {"HEAD"}:
            for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": f"Basic {PASSWORD}"}):
                assert client.request(method, path, headers=headers).status_code == 401, (method, path)
                checked += 1
    assert checked >= 30


def test_health_is_public_and_gives_no_detail(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_api_docs_are_not_served(client):
    auth = _login(client)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path, headers=auth).status_code == 404


@pytest.mark.parametrize("username,password", [("judge", "wrong"), ("other", PASSWORD), ("", ""), ("judge", "é" * 20)])
def test_wrong_login_gets_no_token(client, username, password):
    response = client.post("/v1/session", json={"username": username, "password": password})
    assert response.status_code == 401
    assert "token" not in response.json()


def test_judge_can_play_both_roles_but_the_proposer_still_cannot_approve(client):
    auth = _login(client)
    refused = _approve(client, auth, "demo-analyst")
    assert refused.status_code == 403
    assert client.post(f"/v1/cases/{CASE}/commit", headers=auth).json()["outcome"] == "PENDING_APPROVAL"
    assert _approve(client, auth, "demo-manager").status_code == 200
    assert client.post(f"/v1/cases/{CASE}/commit", headers=auth).json()["outcome"] == "EXECUTED"
    assert client.get("/v1/ledger/verify", headers=auth).json()["intact"] is True


def test_the_login_name_is_not_an_approver(client):
    assert _approve(client, _login(client), "judge").status_code == 403


def test_each_login_has_its_own_cases_and_ledger(client):
    first, second = _login(client), _login(client)
    before = _status(client, second)
    assert _approve(client, first, "demo-manager").status_code == 200
    client.post(f"/v1/cases/{CASE}/commit", headers=first)
    assert _status(client, first) == "EXECUTED"
    assert _status(client, second) == before
    assert client.get(f"/v1/cases/{CASE}/ledger", headers=second).json() == []


def test_reset_restores_only_my_sandbox(client):
    first, second = _login(client), _login(client)
    for auth in (first, second):
        _approve(client, auth, "demo-manager")
        client.post(f"/v1/cases/{CASE}/commit", headers=auth)
    assert client.post("/v1/session/reset", headers=first).status_code == 200
    assert _status(client, first) == "OPEN"
    assert client.get(f"/v1/cases/{CASE}/ledger", headers=first).json() == []
    assert _status(client, second) == "EXECUTED"


def test_logout_ends_the_login(client):
    auth = _login(client)
    assert client.delete("/v1/session", headers=auth).status_code == 200
    assert client.get("/v1/cases", headers=auth).status_code == 401
    assert client.post("/v1/session/reset", headers=auth).status_code == 401


def test_login_expires():
    now = [0.0]
    client = TestClient(create_hosted_app("judge", PASSWORD, clock=lambda: now[0]))
    auth = _login(client)
    now[0] = hosted.SESSION_TTL_SECONDS - 1
    assert client.get("/v1/cases", headers=auth).status_code == 200
    now[0] = hosted.SESSION_TTL_SECONDS
    assert client.get("/v1/cases", headers=auth).status_code == 401


def test_oldest_unused_login_is_dropped_at_the_limit(monkeypatch):
    monkeypatch.setattr(hosted, "MAX_SESSIONS", 2)
    ticks = iter(range(1000))
    client = TestClient(create_hosted_app("judge", PASSWORD, clock=lambda: float(next(ticks))))
    first, second = _login(client), _login(client)
    assert client.get("/v1/cases", headers=first).status_code == 200  # first is now the most recent
    third = _login(client)
    assert client.get("/v1/cases", headers=second).status_code == 401
    assert client.get("/v1/cases", headers=first).status_code == 200
    assert client.get("/v1/cases", headers=third).status_code == 200


def test_large_or_undeclared_bodies_are_refused(client):
    assert client.post("/v1/session", content=b"x" * (hosted.MAX_BODY_BYTES + 1)).status_code == 413
    assert client.post("/v1/session", content=iter([b"{}"])).status_code == 411
