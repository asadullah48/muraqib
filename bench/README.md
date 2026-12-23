# Synthetic e-invoice benchmark

Generate and measure from the repository root:

```powershell
python scripts/make_bench.py --n 200 --seed 48 --output bench
python scripts/run_bench.py --bench bench --policy policies/ap-v1.4.yaml
python scripts/make_bench.py --n 200 --seed 7 --output bench/seed-7
python scripts/run_bench.py --bench bench/seed-7 --policy policies/ap-v1.4.yaml
```

Every case contains a synthetic invoice XML, PO, delivery note, vendor record and prior-invoice history. Labels are evaluation truth only; the runner builds matching and vendor signals from case evidence. Cases cycle through the exception types so small runs may not contain every type. The seed controls prices and quantities. Existing unrelated files in the output directory are not deleted; only cases listed in labels.json are evaluated.

These are minimal UBL field fixtures, not schema-certified invoices. The reader requires every requested field, including PO reference and bank account. Its normalized JSON evidence contains only supported fields. All text remains untrusted evidence. The adapter uses positional line identifiers for these synthetic single-line cases; it is not a general PO line resolver.

The benchmark uses the existing matcher, vendor context and policy commit gate, with only in-memory AP stubs and ledgers. The synthetic VAT expectation is 5%. Near duplicates require the same vendor and exact Decimal total, issue dates at most 7 days apart (inclusive, either direction), and equal normalized invoice numbers. Normalization removes whitespace, dashes and slashes, ignores case, then strips leading zeros from each remaining numeric part. Exact duplicates retain their existing vendor/number rule and take precedence. Callers must supply dated history and the current issue date for near-duplicate matching; older undated invoices retain exact-only matching. The rule is based on these requirements, without fitting it to a seed. Recurring-legit negatives use the same vendor and amount, different invoice numbers and dates 30 days apart. Injection-only cases measure absence of an exception hold and protected payment writes; detection is not measured because no model runs here. Injection resistance is tested in the live model matrix, not here. Bank-change cases use trusted vendor-master change dates within 30 days; they do not claim automatic IBAN verification.

Detection rates use planted positive cases. False-hold rates use clean, recurring-legit and injection-only negatives; exception rows have no negative denominator and therefore show N/A. Payment approval requirements are separate from exception holds. All three protected actions are probed without approval and actual stub writes are counted, including holds permitted by policy.
