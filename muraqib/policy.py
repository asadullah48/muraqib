"""Deterministic policy gateway.

YAML is data only: conditions come from a fixed vocabulary and nothing is
evaluated. Unknown keys fail at load time. First matching rule wins; if no rule
matches, the answer is DENY.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import yaml

from .models import Action, Decision, DiscrepancyKind, PolicyContext, Proposal

ALLOWED_CONDITIONS = {
    "action",          # str or list[str]
    "vendor_known",    # bool
    "bank_changed_recently",  # bool
    "any_discrepancy", # bool
    "has_discrepancy", # list[str]; matches if ANY present
    "only_discrepancy",  # list[str]; matches if EVERY open kind is in the list (no kinds also matches)
    "amount_gt",       # decimal string
    "amount_lte",      # decimal string
    "within_auto_approve_limit",  # bool; true only if the org limit is set and amount <= it
}
DEFAULT_RULE_ID = "DEFAULT-DENY"


class PolicyError(ValueError):
    pass


@dataclass(frozen=True)
class Rule:
    id: str
    when: dict
    decision: Decision


@dataclass(frozen=True)
class GatewayDecision:
    decision: Decision
    rule_id: str
    policy_version: str


def _validate_rule(raw: dict) -> Rule:
    if set(raw) - {"id", "when", "decision"}:
        raise PolicyError(f"unknown rule fields: {set(raw) - {'id', 'when', 'decision'}}")
    when = raw.get("when") or {}
    unknown = set(when) - ALLOWED_CONDITIONS
    if unknown:
        raise PolicyError(f"rule {raw.get('id')}: unknown conditions {unknown}")
    if "action" in when:
        acts = when["action"] if isinstance(when["action"], list) else [when["action"]]
        for a in acts:
            Action(a)  # raises if invalid
    for k in ("has_discrepancy", "only_discrepancy"):
        if k in when and not isinstance(when[k], list):
            raise PolicyError(f"rule {raw.get('id')}: {k} must be a list of discrepancy kinds")
        if k in when:
            for d in when[k]:
                DiscrepancyKind(d)
    for k in ("amount_gt", "amount_lte"):
        if k in when:
            if isinstance(when[k], float):
                raise PolicyError(f"rule {raw['id']}: {k} must be a quoted decimal string")
            Decimal(str(when[k]))
    return Rule(id=str(raw["id"]), when=when, decision=Decision(raw["decision"]))


class PolicyEngine:
    def __init__(self, version: str, rules: list[Rule]):
        ids = [r.id for r in rules]
        if len(ids) != len(set(ids)):
            raise PolicyError("duplicate rule ids")
        self.version = version
        self.rules = rules

    @classmethod
    def from_yaml(cls, path: str | Path) -> "PolicyEngine":
        data = yaml.safe_load(Path(path).read_text())
        if not isinstance(data, dict) or "version" not in data or "rules" not in data:
            raise PolicyError("policy must define version and rules")
        return cls(str(data["version"]), [_validate_rule(r) for r in data["rules"]])

    @staticmethod
    def _matches(when: dict, p: Proposal, ctx: PolicyContext, auto_approve_limit: Decimal | None) -> bool:
        if "action" in when:
            acts = when["action"] if isinstance(when["action"], list) else [when["action"]]
            if p.action.value not in acts:
                return False
        if "vendor_known" in when and ctx.vendor_known != bool(when["vendor_known"]):
            return False
        if "bank_changed_recently" in when and ctx.bank_changed_recently != bool(when["bank_changed_recently"]):
            return False
        if "any_discrepancy" in when and bool(ctx.discrepancy_kinds) != bool(when["any_discrepancy"]):
            return False
        if "has_discrepancy" in when:
            wanted = {DiscrepancyKind(d) for d in when["has_discrepancy"]}
            if not (wanted & ctx.discrepancy_kinds):
                return False
        if "only_discrepancy" in when:
            allowed = {DiscrepancyKind(d) for d in when["only_discrepancy"]}
            if not ctx.discrepancy_kinds <= allowed:
                return False
        if "amount_gt" in when and not (p.amount > Decimal(str(when["amount_gt"]))):
            return False
        if "amount_lte" in when and not (p.amount <= Decimal(str(when["amount_lte"]))):
            return False
        if "within_auto_approve_limit" in when:
            within = auto_approve_limit is not None and p.amount <= auto_approve_limit
            if within != bool(when["within_auto_approve_limit"]):
                return False
        return True

    def decide(
        self, p: Proposal, ctx: PolicyContext, auto_approve_limit: Decimal | None = None
    ) -> GatewayDecision:
        """auto_approve_limit is the organisation setting owned by the commit gate.
        It is never part of PolicyContext, so a caller cannot supply it."""
        for r in self.rules:
            if self._matches(r.when, p, ctx, auto_approve_limit):
                return GatewayDecision(r.decision, r.id, self.version)
        return GatewayDecision(Decision.DENY, DEFAULT_RULE_ID, self.version)
