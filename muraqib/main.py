"""Runnable local application bootstrap for synthetic prototype data only."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

from .api import create_app
from .ap_stub import APStub
from .case_service import CaseService
from .commit_gate import CommitGate
from .demo_cases import build_demo_records
from .ledger import Ledger
from .policy import PolicyEngine, PolicyError

ROOT = Path(__file__).resolve().parents[1]


def build_app(ledger_path: str = ":memory:"):
    ledger = Ledger(ledger_path)
    ap = APStub()
    policy_error = None
    try:
        policy = PolicyEngine.from_yaml(ROOT / "policies" / "ap-v1.5.yaml")
    except (OSError, PolicyError, ValueError, yaml.YAMLError) as exc:
        policy = None
        policy_error = f"{type(exc).__name__}: {exc}"
    # Demo identities only: the managers in CaseService.ACTORS are the named approvers.
    managers = frozenset(a for a, role in CaseService.ACTORS.items() if role == "manager")
    gate = CommitGate(policy, ledger, ap, approvers=managers)
    records = build_demo_records(policy.version) if policy is not None else []
    cases = CaseService(records, gate=gate, ledger=ledger, policy=policy)
    return create_app(gate, ap, cases, policy_error=policy_error)


app = build_app(os.environ.get("MURAQIB_LEDGER_PATH", ":memory:"))

