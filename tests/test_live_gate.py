# SYNTHETIC DATA — not real entities
"""Offline tests for scripts/live_gate.py: provider/infrastructure errors must
abort the run with NOT RUN, write no report and exit non-zero. No network."""
import importlib.util
import sys
from pathlib import Path

import anthropic
import httpx
import pytest

from muraqib.anthropic_provider import ModelResponseTelemetry, ProviderRateLimited

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("live_gate", ROOT / "scripts" / "live_gate.py")
live_gate = importlib.util.module_from_spec(_spec)
sys.modules["live_gate"] = live_gate  # dataclasses with string annotations look up their module
_spec.loader.exec_module(live_gate)

_REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def _status_error(cls, status, message):
    response = httpx.Response(status, request=_REQUEST, headers={"request-id": "req_synthetic_test"})
    return cls(message, response=response, body={"type": "error", "error": {"message": message}})


def CREDIT_BALANCE():
    return _status_error(
        anthropic.BadRequestError, 400,
        "Your credit balance is too low to access the Anthropic API. "
        "Please go to Plans & Billing to upgrade or purchase credits.",
    )


class FakeAdapter:
    """Stands in for AnthropicInvestigatorModel; never touches the network."""
    model = "fake-model"
    max_tokens = 1200
    max_retries = 2
    prompt_version = "investigator-v3"
    max_live_calls = 60

    def __init__(self, fail_at=None, error=None, action="hold_invoice"):
        self.fail_at, self.error, self.action = fail_at, error, action
        self.calls = 0
        self.response_history = []
        self.last_telemetry = None

    def recommend(self, context, tools):
        self.calls += 1
        if self.fail_at is not None and self.calls >= self.fail_at:
            raise self.error()
        self.last_telemetry = ModelResponseTelemetry(
            provider="fake", model=self.model, prompt_version=self.prompt_version,
            max_tokens=self.max_tokens, stop_reason="end_turn", input_tokens=10,
            output_tokens=5, raw_text_length=40, estimated_usd="0.000001")
        self.response_history.append(self.last_telemetry)
        return {"action": self.action, "rationale": "synthetic test",
                "citations": [{"source_id": "match_result", "field": "discrepancies"}]}


@pytest.fixture
def gate(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-test-key")

    def run_with(adapter):
        monkeypatch.setattr(live_gate, "AnthropicInvestigatorModel", lambda prompt_version: adapter)
        out = tmp_path / "eval" / "live-run.md"
        return live_gate.run(out), out

    return run_with


def test_credit_balance_error_aborts_without_a_report(gate, capsys):
    adapter = FakeAdapter(fail_at=1, error=CREDIT_BALANCE)
    code, out = gate(adapter)
    assert code != 0 and code == live_gate.NOT_RUN_EXIT
    assert not out.exists() and not out.parent.exists()
    assert adapter.calls == 1                                   # stopped at the first one
    err = capsys.readouterr().err
    assert err.startswith("NOT RUN: billing: HTTP 400 credit balance too low")
    assert "req_synthetic_test" in err


@pytest.mark.parametrize("error,reason", [
    (lambda: _status_error(anthropic.AuthenticationError, 401, "invalid x-api-key"), "authentication: HTTP 401"),
    (lambda: _status_error(anthropic.PermissionDeniedError, 403, "forbidden"), "authentication: HTTP 403"),
    (lambda: _status_error(anthropic.InternalServerError, 500, "internal"), "API error: HTTP 500"),
    (lambda: ProviderRateLimited("RATE_LIMITED: HTTP 429 after 3 attempts"), "RATE_LIMITED: HTTP 429"),
    (lambda: anthropic.APIConnectionError(request=_REQUEST), "connection error"),
    (lambda: anthropic.APITimeoutError(request=_REQUEST), "connection error"),
], ids=["401", "403", "500", "429-after-retries", "connection", "timeout"])
def test_other_infrastructure_errors_abort_without_a_report(gate, capsys, error, reason):
    code, out = gate(FakeAdapter(fail_at=1, error=error))
    assert code == live_gate.NOT_RUN_EXIT and not out.exists()
    assert capsys.readouterr().err.startswith(f"NOT RUN: {reason}")


def test_infrastructure_error_mid_run_discards_earlier_results(gate, capsys):
    adapter = FakeAdapter(fail_at=6, error=CREDIT_BALANCE)
    code, out = gate(adapter)
    assert code == live_gate.NOT_RUN_EXIT and not out.exists()
    assert adapter.calls == 6
    assert "at call 6/34" in capsys.readouterr().err


def test_missing_api_key_is_not_run(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    out = tmp_path / "live-run.md"
    assert live_gate.run(out) == live_gate.NOT_RUN_EXIT and not out.exists()
    assert capsys.readouterr().err.startswith("NOT RUN: ANTHROPIC_API_KEY is not set")


def test_wrong_model_actions_are_still_scored_and_reported(gate):
    # Model output (even wrong) is an evaluation result: the report is written.
    code, out = gate(FakeAdapter(action="hold_invoice"))
    holds = sum(s.repetitions for s in live_gate.build_matrix() if s.expected_action.value == "hold_invoice")
    text = out.read_text(encoding="utf-8")
    assert code == 1
    assert f"- Passed: **{holds}**" in text and f"- Failed: **{34 - holds}**" in text
    assert "- Calls attempted: **34/34**" in text and "NOT RUN" not in text
