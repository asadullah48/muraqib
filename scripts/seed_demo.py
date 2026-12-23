# SYNTHETIC DATA — not real entities
"""Validate and print the deterministic records loaded by the demo API."""
from __future__ import annotations

from pathlib import Path

from muraqib.demo_cases import build_demo_records
from muraqib.policy import PolicyEngine

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_RECORDS = 6


def main() -> None:
    policy = PolicyEngine.from_yaml(ROOT / "policies" / "ap-v1.5.yaml")
    records = build_demo_records(policy.version)
    if len(records) != EXPECTED_RECORDS:
        raise RuntimeError(
            f"expected {EXPECTED_RECORDS} synthetic demo records, found {len(records)}"
        )

    print("SYNTHETIC DATA — not real entities")
    print(f"Validated {len(records)} in-memory demo records for policy {policy.version}:")
    for record in records:
        discrepancy_names = ", ".join(sorted(kind.value for kind in record.match_result.kinds))
        print(
            f"- {record.case_id}: {record.invoice.invoice_id} | "
            f"{record.proposal.action.value} | {discrepancy_names or 'CLEAN'}"
        )
    print("The API loads the same records at startup; this script does not write real data.")


if __name__ == "__main__":
    main()
