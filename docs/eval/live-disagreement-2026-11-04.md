# Live model disagreement — 4 November 2026

**Status:** Recorded observation. Not a pass, not a model-accuracy claim.

## What happened

`tests/test_live_model.py::test_live_anthropic_investigator_recommends_credit_note`
called the live Anthropic investigator on the synthetic over-PO price plus VAT
mismatch case. The model recommended `hold_invoice`. The test expects
`request_credit_note`.

## Was it caused by the day's changes?

No. With all of the day's uncommitted changes stashed (the code at `fa6214e`),
the same test failed the same way: `hold_invoice` instead of
`request_credit_note`.

## What this does and does not mean

- No protected AP write happened. The investigator only recommends; the commit
  gate and policy decide.
- Both actions are defensible for a quantified overcharge. Whether AP teams
  request a credit note directly or hold the invoice first is still
  **TO BE VALIDATED** in practitioner interviews (see
  `docs/policy/action-selection.md` and the credit-note-vs-hold row in
  `docs/claims-register.md`).
- The test's expectation was not changed.

## Follow-up

- Live tests are excluded from the default run with a `live` pytest marker;
  run them with `pytest -m live`.
- Revisit the expected action after further practitioner interviews.
