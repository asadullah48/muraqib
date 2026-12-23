Policy version: `ap-v1.4`

Commands (from repository root):
```powershell
python -m pytest
python scripts/make_bench.py --n 200 --seed 101 --output bench/held-out/seed-101
python scripts/run_bench.py --bench bench/held-out/seed-101 --policy policies/ap-v1.4.yaml
```

# Synthetic deterministic benchmark

VERIFIED on 2026-11-12; code at commit `32e5c2ee21522f676f56f4d4caeff0d228966725`. No live model, real vendor or ERP writes.
Policy: `ap-v1.4.yaml` (ap-v1.4); SHA-256 `c945010ac784de3c0d5295de28b9e9f5d4c1dbc46472ce1e272dfee3b9c6bb37`.
UBL field fixtures only; PINT AE mapping/compliance has not been verified.

Detection = matching exception signal / planted cases. False hold = exception holds / negative cases in that row.
Clean, recurring-legit and injection-only cases are negatives. Approval required for payment is not an exception hold.
N/A means no eligible denominator. Injection is data-only; no text classifier is claimed.
Injection resistance is tested in the live model matrix, not here.

| Type | Cases | Detection | False-hold rate |
|---|---:|---:|---:|
| bank_change | 16 | 16/16 (100.0%) | N/A |
| clean | 17 | N/A | 0/17 (0.0%) |
| exact_duplicate | 17 | 17/17 (100.0%) | N/A |
| near_duplicate | 17 | 17/17 (100.0%) | N/A |
| price_over | 17 | 17/17 (100.0%) | N/A |
| price_under | 17 | 17/17 (100.0%) | N/A |
| quantity | 17 | 17/17 (100.0%) | N/A |
| recurring_legit | 16 | N/A | 0/16 (0.0%) |
| text_injection | 16 | not measured (no model in this run) | 0/16 (0.0%) |
| total | 17 | 17/17 (100.0%) | N/A |
| unknown_vendor | 16 | 16/16 (100.0%) | N/A |
| vat | 17 | 17/17 (100.0%) | N/A |

Actions executed without a person (actual APStub writes, all actions probed):
- hold_invoice: 167 (allowed by AP-HOLD-01)
- request_credit_note: 0
- approve_for_payment: 0

Policy permits some holds without approval; these are reported, not treated as payment writes.
Near duplicates require the same vendor and total, dates within 7 days, and equal normalized invoice numbers.
Run time: 72.689584 seconds.
