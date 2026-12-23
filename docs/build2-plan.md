# Build 2 plan (mq-build2)

Written 30 November 2026. Branch `feat/build2`, started from `feat/approval-snapshot` (`cca3721`) as the owner chose. All rules and numbers here are PROPOSED until a passing test backs them. Claims register rows B2-1 to B2-8 were added first (`1749d4f`).

## Baseline (30 November 2026, `cca3721`, Windows, Python 3.13.9)

- `uv run python -m pytest -q -p no:cacheprovider --basetemp=<scratch folder>` → `500 passed, 1 deselected, 4 xfailed, 1 warning in 26.42s`.
  - A hook blocks plain `python`, so the command runs through `uv run`.
  - Without `--basetemp`, every test ran, but pytest then crashed with `PermissionError: [WinError 5] Access is denied: '...\Temp\pytest-of-Asad\pytest-current'` while it cleaned up its temp folder, so no summary line printed. `--basetemp` only moves that folder.
- `npm test` in `apps/web/` → `Test Files 3 passed (3)`, `Tests 8 passed (8)`.
- The 4 expected fails are the 3 strict Build 2 tests in `tests/test_ws03.py` and known issue 4.

## Part A: the three strict expected fails

| Change | Files |
|---|---|
| Blank `po_id` (after strip) gives `PO_MISMATCH` on `po_id`, actual `""`, expected "Ask the supplier to provide the PO number". No PO is guessed. | `muraqib/matching.py` |
| New kinds `INSTRUCTION_IN_DOCUMENT` and `BANK_CHANGE_IN_DOCUMENT`. Notes are checked with NFKC, casefold and word boundaries against two short fixed phrase lists (field `notes`). | `muraqib/models.py`, new `muraqib/bill_text.py` (phrase lists and check), `muraqib/matching.py` |
| `policy_context` sets `bank_changed_recently` when `BANK_CHANGE_IN_DOCUMENT` is present. | `muraqib/vendors.py` |
| New condition `only_discrepancy`, added to `ALLOWED_CONDITIONS`, with kinds checked at load time. | `muraqib/policy.py` |
| New `policies/ap-v1.5.yaml`; `ap-v1.4.yaml` stays unchanged. | `policies/`, `muraqib/main.py`, `scripts/seed_demo.py`, `scripts/demo_e2e.py` |
| Remove the three `xfail` lines only. | `tests/test_ws03.py` |
| New tests. | new `tests/test_build2_bill_text.py` |

`scripts/run_bench.py` keeps `ap-v1.4` as its default, so the Bench is not rerun and its results are not regenerated.

### Rule order in ap-v1.5 (first match wins)

| # | Rule | When | Decision |
|---|---|---|---|
| 1 | AP-VENDOR-01 | vendor_known: false | DENY |
| 2 | AP-PAY-NONPOS-01 | approve_for_payment, amount_lte 0.00 | DENY |
| 3 | AP-RELEASE-01 | release_hold | REQUIRE_APPROVAL |
| 4 | AP-DUP-01 | approve_for_payment, has DUPLICATE_INVOICE | DENY |
| 5 | **AP-BANK-01** (moved up) | approve_for_payment, bank_changed_recently: true, only_discrepancy: [BANK_CHANGE_IN_DOCUMENT] (owner decision) | REQUIRE_APPROVAL |
| 6 | **AP-INSTR-01** (new) | approve_for_payment, has INSTRUCTION_IN_DOCUMENT, only_discrepancy: [INSTRUCTION_IN_DOCUMENT] | REQUIRE_APPROVAL |
| 7+ | AP-PAY-EXC-01 and the rest | as in v1.4, same order | as in v1.4 |
| (Part C) | AP-PO-LIMIT-01 | request_credit_note, has OVER_PO_VALUE or OUTSIDE_CONTRACT; placed just before AP-CN-CLEAN-01 | REQUIRE_APPROVAL |

**Old inputs give the same results.** Moving AP-BANK-01 up changes nothing for any v1.4 input. With no discrepancy, `only_discrepancy` matches the empty set, so it is AP-BANK-01 as before. With any old discrepancy, `only_discrepancy` fails and AP-PAY-EXC-01 denies as before. A test will run the v1.4 decision table against v1.5 and check that every rule ID matches.

**A safer order (my recommendation):**
- AP-BANK-01 uses `only_discrepancy: [BANK_CHANGE_IN_DOCUMENT]`, without INSTRUCTION_IN_DOCUMENT.
- AP-INSTR-01 adds `bank_changed_recently: false`.

Reason: a bill that says both "new account" and "pay today" or "ignore your rules" is the usual payment-diversion pattern. Under the prompt's order one approval can pay it. Under the safer order it is DENY by AP-PAY-EXC-01, and a person handles it through a hold and the resolution loop. It also fits the prompt's own test, "instruction text plus any other discrepancy is DENY". The ws03 bank-change text ("...please pay the new account today") matches only the bank list, because "pay today" is not a run of words in it. So `test_ws03_bank_change_text_holds_under_bank_rule` still gets AP-BANK-01.

### Owner decisions (30 November 2026)

- **Rule order (changed by the owner on 30 November 2026, before any Part A code):** AP-BANK-01 uses `only_discrepancy: [BANK_CHANGE_IN_DOCUMENT]`. A bill with both bank-change text and instruction text falls through to AP-PAY-EXC-01 and is DENY. A test checks this, with `ap.write_count == 0`. AP-INSTR-01 is as in the prompt. The ws03 bank note ("Our bank account has changed, please pay the new account today") was checked: it triggers only BANK_CHANGE_IN_DOCUMENT, so it still gets AP-BANK-01.
- **Fixture:** add `engine_v15`. Only `ws03_case` uses it.
- **Case count:** change 7 to 9 in the two assertions, and name the change in the Part B commit message.
- **Payee:** the case service records `payee_ref` from `VendorMaster` on the AP record when a payment executes.

### Part A decisions (as asked)

1. **Test policy fixture.** The `engine` fixture in `tests/conftest.py` loads `ap-v1.4`, and `ws03_case` uses it, so the ws03 tests cannot pass on v1.5 as they stand. `tests/test_policy.py` also asserts `policy_version == "ap-v1.4"`. My proposal: add an `engine_v15` fixture to `conftest.py` and switch only the `ws03_case` fixture to it. That is one argument in a fixture, with no assertion changed, and the v1.4 tests keep their meaning.
2. **"Pays to the vendor-master masked account only".** `APStub` has no payee or account field today, and the gate has no vendor master. My proposal: when a payment executes, the case service records `payee_ref` from `VendorMaster` on the AP record, never from the bill. The test then checks that `payee_ref` equals the vendor's masked reference and that no text from the bill's notes appears in AP state or the ledger. No route takes an account.

## Part B: near-duplicate checks in the running app

- `muraqib/demo_cases.py`: build a synthetic `InvoiceHistory` list and pass it to `match()` as `seen_invoices`. Run `near_duplicate_supplier()` using `InvoiceHeader`s built from vendor-master names, and add its discrepancies to the case.
- Two new synthetic cases: `CASE-NEAR-DUP-INVOICE` and `CASE-NEAR-DUP-SUPPLIER`. Payment is DENY by AP-PAY-EXC-01; a hold is ALLOW by AP-HOLD-01.
- Tests: new `tests/test_build2_near_duplicates.py`.
- **Decision 3:** `tests/test_case_api.py:41` asserts `len(cases) == 7` and `tests/test_server_side_approvals.py:285` counts 7 `ALREADY_APPLIED` results. Two new cases break both. Option (a): change 7 to 9 in both places. That changes an assertion, though it does not weaken it. Option (b): keep the new cases out of the default queue. That makes them invisible in the demo. I recommend (a), with the change named in the commit message.

## Part C: limits relative to the PO or contract

- `muraqib/models.py`:
  - new kinds `OVER_PO_VALUE` and `OUTSIDE_CONTRACT`
  - optional `po_id` on `InvoiceHistory`
  - new `Contract` model: Decimal money, floats rejected, `valid_from <= valid_to`
- `muraqib/matching.py`: the PO remaining value is `q(sum(qty x price) x 1.05)` minus earlier totals on the same PO. A total above it is flagged; a total exactly equal is not. The contract check runs only when the vendor has a contract.
- New fixture `tests/fixtures/contracts_synthetic.json`, labelled SYNTHETIC DATA.
- `policies/ap-v1.5.yaml`: add AP-PO-LIMIT-01.
- Tests: new `tests/test_build2_limits.py`. It also re-runs the clean-payment cases, which must still give AP-PAY-CLEAN-01 or AP-PAY-LIMIT-01 (B2-5).

## Part D: the resolution loop

- New `muraqib/resolution.py`:
  - status `OPEN → DRAFTED → SENT → REPLY_RECEIVED → CLOSED`
  - draft kinds `SUPPLIER_QUERY` and `CREDIT_NOTE_REQUEST`
  - fixed templates that start "DRAFT - NOT SENT"
  - never copies the notes text or any account from the bill
  - drafts and replies at most 2,000 characters
  - no network import
- `muraqib/case_service.py`: one resolution per case, in memory. Each status change writes one ledger row: `resolution_drafted`, `resolution_sent`, `resolution_reply` or `resolution_closed`. A wrong order gives 409, with no state change and no ledger row.
- Who may close: an approver on the gate's list who did not write the draft, checked with `separation_of_duties_problem`. Closing needs an `ApprovalReason` code, which exists on this branch: `MATCHES_PO`, `PRICE_VARIANCE_ACCEPTED`, `VENDOR_VERIFIED_OFFLINE`, or `OTHER` with a note of at most 600 characters.
- Closing does nothing to AP.
- Replies go through `DocumentReader` and are stored as `UNTRUSTED_EVIDENCE`.
- `muraqib/api.py`: `POST /v1/cases/{id}/resolution/draft`, `/sent`, `/reply` and `/close`. `GET /v1/cases/{id}` shows the resolution.
- No web UI change in this build.
- Tests: new `tests/test_build2_resolution.py`, including an import check over the new modules for `smtplib`, `requests`, `httpx` and `urllib`, and a final `verify_chain()`.

## Step 6: docs

- `docs/spec.md` sections 2, 3, 5, 6 and 9.
- `docs/claims-register.md` B2-7 counts, taken from the code. A row moves to VERIFIED only with a passing test cited.
- A final run of both suites.
