# Muraqib — governed invoice-exception agent

Governed invoice-exception agent for the Create AI Agents Championship (Best Business AI Agent). Uses **synthetic data only**.

> Published as a clean copy; earlier history is private. Commit IDs, branches and pull request numbers in the docs refer to that private history and do not open here.

The AI investigates and proposes. Every protected action goes through a deterministic commit gate, which allows it, requires approval or denies it, and records the evidence.

## What's here

| Module | Role |
|---|---|
| `muraqib/models.py` | Typed Pydantic models; money as `Decimal` (floats rejected) |
| `muraqib/matching.py` | 3-way match (PO ↔ delivery note ↔ invoice): price tolerance, qty vs ordered/delivered, subtotal, scenario 5% VAT, total, duplicates, unmapped lines |
| `muraqib/policy.py` + `policies/ap-v1.5.yaml` | Policy gateway. YAML is data only, using a fixed condition vocabulary; unknown keys fail at load; no matching rule → DENY |
| `muraqib/ledger.py` | Append-only SHA-256 hash chain on SQLite. Tamper-*evident* (not immutable); `verify_chain()` returns the first broken seq |
| `muraqib/ap_stub.py` | Synthetic AP system (not an ERP). Idempotent, with authoritative lookup and timeout fault injection |
| `muraqib/commit_gate.py` | The only path to a write: re-check policy → exact approval binding / expiry / revocation → log intent → execute → reconcile. Fails closed |
| `muraqib/api.py` | FastAPI boundary; exposes reads and one governed commit route, never a raw AP write route |
| `muraqib/documents.py` | Bounded UTF-8 text/JSON reader that labels all document content as untrusted evidence |
| `muraqib/investigator.py` | Read-only investigator contract with typed recommendations and citation validation |
| `muraqib/anthropic_provider.py` | The only live adapter: Anthropic structured output, synthetic-only gate, bounded calls/retries and usage/cost logs |
| `muraqib/case_service.py` | In-memory synthetic case workflow; creates server-bound approvals and exposes ledger views |
| `muraqib/hosted.py` | Password-protected entry point for the hosted judge demo; one separate sandbox per login |
| `apps/web/` | Next.js 15 review UI for the synthetic queue, evidence, exact approval and audit trail |

## Payment policy (ap-v1.5)

The running app uses `policies/ap-v1.5.yaml`. The Bench runner (`scripts/run_bench.py`) still defaults to `ap-v1.4` on purpose, so its recorded results stay valid without a rerun (see [`docs/build2-plan.md`](docs/build2-plan.md)).

By default, a clean payment requires human approval. The optional organisation
`auto_approve_limit` is a `Decimal`, initially `None`. A clean, positive payment
can return `ALLOW` only within both that limit and the AED 5,000 ceiling
(**TO BE VALIDATED**). Recent bank changes still require approval, and open
invoice discrepancies prevent payment.

Limit changes go through `CommitGate.commit_setting_change`, require approval
of the exact change by someone other than the requester, and record old and new
values in the ledger. The prototype checks separation of duties only: it does
not authenticate an organisation policy-owner role, expose a settings route,
or persist the limit across commit-gate restarts.

A below-PO unit price is flagged `PRICE_UNDER_PO`; its hold requires approval
under `AP-PRICE-UNDER-01`, while payment remains denied. Unknown vendor = flag,
take no action, send to a person: `AP-VENDOR-01` denies every AP action, including
hold. The case stays in the human review queue; no automatic routing or
notification is implemented.

## Run the tests

```bash
pip install -e ".[dev]"
pytest -q
cd apps/web && npm install && npm test
```

Windows PowerShell (needs Python 3.11 or newer and Node.js; run from the repository root):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
cd apps/web
npm.cmd install
npm.cmd test
```

`1 deselected, 1 xfailed` in the pytest summary is expected. The deselected test
is the paid live-model test (`tests/test_live_model.py`), which runs only with
`pytest -m live`. The xfailed test (`tests/test_server_side_approvals.py`) records
a known issue: a second release request clears an already approved release.

## Run the demo locally

No API key is needed: the local demo makes no live-model calls.

If port 3000 or 8000 is busy, stop the other program using it first.

Backend (two commands, from the repository root):

```bash
pip install -e ".[dev]"
python -m uvicorn muraqib.main:app --reload
```

Frontend (two commands, in a second terminal):

```bash
cd apps/web
npm install && npm run dev
```

Windows PowerShell (needs Python 3.11 or newer and Node.js; start both terminals in the repository root):

Terminal 1, API (start this first):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m uvicorn muraqib.main:app --reload
```

Terminal 2, web:

```powershell
cd apps/web
npm.cmd install
npm.cmd run dev
```

Open `http://127.0.0.1:3000`. The web server calls the API at
`http://127.0.0.1:8000` by default. To use another local API URL, copy
`apps/web/.env.local.example` to `apps/web/.env.local` and edit the server-only
value. Never put an API key in a `NEXT_PUBLIC_` variable.

Useful targets: `make test`, `make api`, `make web`, `make seed`, and
`make demo`. `python scripts/seed_demo.py` validates the nine deterministic
in-memory cases. The API loads the same factory at startup.

The local API (`muraqib.main:app`) has no login. The “Acting as” selector is demo-only,
not an identity control: approvals and policy facts are created on the server, but the
API trusts whatever `actor_id` a request sends. Never host `muraqib.main:app`. To put the
demo online, use `muraqib.hosted:app` as described below. Both use synthetic data only.

## Hosted demo for judges

`muraqib/hosted.py` is a separate entry point for a public demo. It serves the same app
behind one judge login:

- Every API route except `/health` and the login itself needs a login token. The check is
  in the API, not only in the web screen.
- The server does not start without `MURAQIB_JUDGE_PASSWORD` (16 characters or more).
- Each login gets its own copy of the cases, AP stub, commit gate and ledger, so judges
  cannot change each other's work. **Reset demo** starts a new copy with a new, empty ledger.
- One judge plays both demo roles with the “Acting as” selector. The login does not prove a
  role. The separation-of-duties rule is unchanged: the analyst who made the proposal is
  still refused when they try to approve it.
- Everything is in memory. A restart or a sleeping free server ends the login and the
  judge logs in again with fresh cases. Logins end after 12 hours.
- It makes no live-model calls and needs no AI key. It is a demo, not a production system.

| Where | Setting | Value |
|---|---|---|
| API host | Build command | `pip install .` |
| API host | Start command | `python -m uvicorn muraqib.hosted:app --host 0.0.0.0 --port $PORT` |
| API host | `MURAQIB_JUDGE_PASSWORD` | a long random password; keep it only in the host's settings |
| API host | `MURAQIB_JUDGE_USERNAME` | optional; default `judge` |
| Web host | Root directory | `apps/web` |
| Web host | `MURAQIB_API_BASE_URL` | the API's `https://` address, with no `/` at the end |

Run exactly one API instance with one worker, because each login lives in that process's memory.

## Phase 1 exit gate

The single written specification is [docs/spec.md](docs/spec.md). Existing test cases are listed in section 6.

- [x] Deterministic fixtures pass (matching, decision table covering every rule + boundaries)
- [x] Protected AP writes only via the commit gate; zero writes in the adversarial trials
- [x] Approval hash mismatch, expiry, revocation and rejection are all denied
- [x] Idempotent replay; timeout-before-write and timeout-after-write reconcile correctly
- [x] Ledger tamper detected at the first, middle and last rows, and on deletion
- [x] Fixture expected results independently reviewed by Codex; all current values are internally consistent. Three business assumptions still require AP practitioner confirmation ([review](docs/expected-results-review.md))
- [x] FastAPI wrapper around the AP stub; no raw AP write endpoint is exposed

## Next (Phase 2)

- [x] UTF-8 text/JSON document boundary; PDF extraction intentionally fails closed for now
- [x] Read-only Investigator tools and typed recommendation boundary
- [x] One Anthropic adapter using environment-only credentials and typed structured output
- [x] Convert an accepted recommendation into a typed proposal
- [x] Controlled offline end-to-end flow through exact approval, commit, replay and reconciliation
- [x] Separate adversarial payment proposal denied with zero AP writes
- [x] Screen-recording script: `python scripts/demo_e2e.py`
- [x] Run the unchanged 34-call live-model matrix: v1 recorded **18/34**, v2
  recorded **27/34**, and bounded-output v3 recorded **34/34**; all recorded
  zero protected AP writes. These are synthetic results, not production claims.
  ([results](docs/live-eval-results.md))

## Phase 3 local review slice

- [x] Nine synthetic cases: clean, price/VAT plus injection, duplicate, quantity mismatch, unknown vendor, below-PO price, recent bank change, near-duplicate invoice and near-duplicate supplier
- [x] Evidence UI keeps document content as visible untrusted plain text
- [x] Exact server-bound approval flow with server-enforced self-approval prohibition
- [x] Governed commit result, ordered ledger and hash-chain verification UI
- [x] API adversarial suite covering injection, tampering, approval misuse, concurrency, timeouts, policy failure and ledger tampering
- [x] Desktop screenshots in [`docs/screens`](docs/screens)
- [x] Password-protected hosted entry point for judges, with one sandbox per login
- [ ] Real user identities and roles, production hosting and production data are intentionally out of scope
