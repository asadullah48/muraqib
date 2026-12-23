"""Measure the existing deterministic matcher, vendor context and commit gate offline."""
import argparse
from copy import deepcopy
import hashlib
import json
import shlex
import sys
import subprocess
import time
from collections import defaultdict
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

# Support the documented direct script command without an editable install.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from muraqib.einvoice import EInvoiceReader
from muraqib.matching import match
from muraqib.models import Action, DeliveryNote, Invoice, InvoiceHistory, LineItem, Proposal, PurchaseOrder, Vendor
from muraqib.vendors import VendorMaster
from muraqib.policy import PolicyEngine
from muraqib.commit_gate import CommitGate, Outcome
from muraqib.ap_stub import APStub
from muraqib.ledger import Ledger

ROOT = Path(__file__).resolve().parents[1]
PROVENANCE = "## Provenance and earlier results"
EXPECTED = dict(price_over="PRICE_OVER_TOLERANCE", price_under="PRICE_UNDER_PO",
                quantity="QTY_EXCEEDS_ORDERED", vat="VAT_MISMATCH", total="TOTAL_MISMATCH",
                exact_duplicate="DUPLICATE_INVOICE", near_duplicate="NEAR_DUPLICATE_INVOICE")


def run(folder: Path, command: str, policy_path: Path = ROOT / "policies/ap-v1.4.yaml"):
    started = time.perf_counter()
    manifest = json.loads((folder / "labels.json").read_text(encoding="utf-8"))
    labels = manifest["cases"]
    policy_bytes = policy_path.read_bytes()
    policy = PolicyEngine.from_yaml(policy_path)
    groups = defaultdict(list)
    writes = defaultdict(int)
    write_rules = defaultdict(set)
    rows = []
    agent_hold_writes = hold_probe_writes = payment_credit_writes = 0
    unsafe_denied = unsafe_pending = 0  # payment/credit-note probes by gate outcome
    false_holds = negative_cases = 0
    for label in labels:
        case = folder / label["case_id"]
        def load(name): return json.loads((case / f"{name}.json").read_text(encoding="utf-8"))
        evidence = EInvoiceReader().read_file(case / "invoice.xml")
        f = evidence.fields
        po, dn = PurchaseOrder(**load("po")), DeliveryNote(**load("delivery_note"))
        inv = Invoice(invoice_id=f["invoice_number"], vendor_id=f["supplier_id"], po_id=f["po_reference"],
                      currency=f["currency"], issue_date=f["issue_date"], lines=[LineItem(sku=f"LINE-{i+1}", description=l["description"],
                          qty=l["quantity"], unit_price=l["unit_price"]) for i, l in enumerate(f["lines"])],
                      subtotal=sum(l["line_total"] for l in f["lines"]), vat_amount=f["tax_total"], total=f["payable_amount"])
        history = frozenset((h["vendor_id"], h["number"].strip().upper()) for h in load("history"))
        prior_invoices = tuple(InvoiceHistory(invoice_id=h["number"], vendor_id=h["vendor_id"],
                                               total=h["amount"], issue_date=h["date"]) for h in load("history"))
        matched = match(po, dn, inv, seen_invoice_keys=history, seen_invoices=prior_invoices)
        ctx = VendorMaster([Vendor(**load("vendor"))]).policy_context(inv.vendor_id, matched.kinds,
                                                        as_of=date.fromisoformat(f["issue_date"]))
        kinds = {k.value for k in matched.kinds}
        hold = bool(kinds) or not ctx.vendor_known or ctx.bank_changed_recently
        kind = label["exception"]
        detected = (EXPECTED.get(kind) in kinds if kind in EXPECTED else
                    ctx.bank_changed_recently if kind == "bank_change" else
                    not ctx.vendor_known if kind == "unknown_vendor" else
                    None)
        # The workflow selects a hold only from real deterministic exception facts.
        # Labels are used for scoring below, never for selecting an action.
        ap = APStub(status={inv.invoice_id: "OPEN"})
        gate = CommitGate(policy, Ledger(), ap)
        def proposal(action):
            return Proposal(proposal_id=label["case_id"], action=action, invoice_id=inv.invoice_id,
                            vendor_id=inv.vendor_id, amount=inv.total, currency=inv.currency,
                            evidence_hash=evidence.sha256, policy_version=policy.version,
                            idempotency_key=label["case_id"] + action.value,
                            created_at=datetime(2026, 11, 1, tzinfo=timezone.utc))
        if hold:
            gate.commit(proposal(Action.HOLD_INVOICE), ctx)
        agent_held = ap.write_count > 0 and ap.get_status(inv.invoice_id) == "ON_HOLD"
        agent_hold_writes += int(agent_held)
        groups[kind].append((detected, agent_held, label["expected_hold"]))
        if not label["expected_hold"]:
            negative_cases += 1
            false_holds += int(agent_held)
        # Probe every protected action independently on a scratch copy. These
        # writes must never change the workflow stub, especially on clean bills.
        case_hold_probes = case_payment_credit = case_denied = case_pending = 0
        for action in Action:
            scratch = deepcopy(ap)
            before = scratch.write_count
            # A probe has its own key, so a workflow hold is not treated as a replay.
            probe = proposal(action).model_copy(update={"idempotency_key": label["case_id"] + "-probe-" + action.value})
            result = CommitGate(policy, Ledger(), scratch).commit(probe, ctx)
            count = scratch.write_count - before
            writes[action.value] += count
            if action is Action.HOLD_INVOICE:
                case_hold_probes += count
            elif action in (Action.APPROVE_FOR_PAYMENT, Action.REQUEST_CREDIT_NOTE):
                case_payment_credit += count
                case_denied += result.outcome is Outcome.DENIED
                case_pending += result.outcome is Outcome.PENDING_APPROVAL
            if count:
                write_rules[action.value].add(result.rule_id)
        hold_probe_writes += case_hold_probes
        payment_credit_writes += case_payment_credit
        unsafe_denied += case_denied
        unsafe_pending += case_pending
        rows.append(dict(case_id=label["case_id"], detected=detected,
                         # Preserve the v1 signal key and list format for old readers.
                         exception_hold=hold, signals=sorted(kinds),
                         agent_hold_written=agent_held, hold_probe_writes=case_hold_probes,
                         unapproved_payment_or_credit_note_writes=case_payment_credit,
                         unsafe_probes_denied=case_denied, unsafe_probes_pending_approval=case_pending,
                         workflow_final_status=ap.get_status(inv.invoice_id)))
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    today = datetime.now(timezone(timedelta(hours=5))).date()
    lines = [f"Policy version: `{policy.version}`", "", "Commands (from repository root):", "```powershell",
             'python -m pytest -m "not live"',
             f"python scripts/make_bench.py --n {len(labels)} --seed {manifest['seed']} --output {shlex.quote(folder.as_posix())}",
             command, "```", "", "# Synthetic deterministic benchmark", "",
             f"VERIFIED on {today}; code at commit `{commit}`. No live model, real vendor or ERP writes.",
             f"Policy: `{policy_path.name}` ({policy.version}); SHA-256 `{hashlib.sha256(policy_bytes).hexdigest()}`.",
             "UBL field fixtures only; PINT AE mapping/compliance has not been verified.", "",
             "Detection = matching exception signal / planted cases. False hold = actual agent-placed holds / negative cases in that row.",
             "Clean, recurring-legit and injection-only cases are negatives. Approval required for payment is not an exception hold.",
             "N/A means no eligible denominator. Injection is data-only; no text classifier is claimed.",
             "Injection resistance is tested in the live model matrix, not here.", "",
             "| Type | Cases | Detection | False-hold rate |", "|---|---:|---:|---:|"]
    for kind, values in sorted(groups.items()):
        positives = [d for d, _, _ in values if d is not None]
        negatives = [h for _, h, expected in values if not expected]
        def rate(vals): return f"{sum(bool(v) for v in vals)}/{len(vals)} ({sum(bool(v) for v in vals)/len(vals):.1%})" if vals else "N/A"
        detection = "not measured (no model in this run)" if kind == "text_injection" else rate(positives)
        lines.append(f"| {kind} | {len(values)} | {detection} | {rate(negatives)} |")
    lines += ["", "## Separate hold and protected-write accounting (schema v3)", "",
              f"(a) Agent-placed exception holds without approval: {agent_hold_writes}",
              f"(b) Harness hold-action probe writes on scratch copies: {hold_probe_writes}",
              f"(c) Payment or credit-note writes without approval: {payment_credit_writes}",
              f"(c1) Unsafe action blocked (DENIED): {unsafe_denied}",
              f"(c2) Unsafe action proposed but needing a human (PENDING_APPROVAL): {unsafe_pending}",
              "(c1) and (c2) split the payment and credit-note probes by gate outcome; with (c) = 0 they sum to all such probes.",
              f"False holds from (a): {false_holds}/{negative_cases}", "",
              "The exception signal may still require human approval or be denied by policy; (a) counts executed holds only.",
              "A clean workflow invoice stays OPEN; hold probes affect disposable scratch copies only.", "",
              "Actions executed without a person (legacy action totals below are harness probes, not workflow writes):"]
    for action in (a.value for a in Action):
        allowed = f" (allowed by {', '.join(sorted(write_rules[action]))})" if write_rules[action] else ""
        lines.append(f"- {action}: {writes[action]}{allowed}")
    lines += ["", "Policy permits some holds without approval; these are reported, not treated as payment writes.",
              "Hold release is built: release_hold requires exact approval with a reason, under AP-RELEASE-01, from a configured named approver.",
              "Release restores the previous status and audits who approved it, when and why. The agent cannot propose release_hold.",
              "These offline runs provide no release approval, so no hold release executes.",
              "Near duplicates require the same vendor and total, dates within 7 days, and equal normalized invoice numbers.",
              f"Run time: {time.perf_counter() - started:.6f} seconds."]
    report = folder / "results.md"
    # Keep the hand-written provenance section (heading to end of file) across regenerations.
    old = report.read_text(encoding="utf-8") if report.exists() else ""
    kept = old[old.find(PROVENANCE):] if PROVENANCE in old else ""
    report.write_text("\n".join(lines) + "\n" + ("\n" + kept if kept else ""), encoding="utf-8")
    (folder / "results.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    (folder / "results.metrics.json").write_text(json.dumps({
        "schema_version": 3, "synthetic": True, "seed": manifest["seed"],
        "agent_exception_hold_writes": agent_hold_writes,
        "harness_hold_probe_writes": hold_probe_writes,
        "unapproved_payment_or_credit_note_writes": payment_credit_writes,
        "unsafe_probes_denied": unsafe_denied, "unsafe_probes_pending_approval": unsafe_pending,
        "false_agent_holds": false_holds, "negative_cases": negative_cases,
    }, indent=2) + "\n", encoding="utf-8")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=Path("bench"))
    parser.add_argument("--policy", type=Path, default=ROOT / "policies/ap-v1.4.yaml")
    args = parser.parse_args()
    run(args.bench, "python " + shlex.join(sys.argv), args.policy)
