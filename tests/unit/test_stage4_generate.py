import pytest

import resolve_cli.pipeline.stage4_generate as stage4
from resolve_cli.types import CodeLocation, LineRange, LocatedCode, TestResults, VerificationResult, VerificationStatus

from tests.factories import make_classification, make_config, make_ticket_data

_GOOD_DIFF = (
    "--- a/foo.py\n+++ b/foo.py\n@@ -1,2 +1,2 @@\n"
    " def add(a, b):\n-    return a - b\n+    return a + b\n"
)


def _located_code():
    return LocatedCode(
        files=[CodeLocation(path="foo.py", line_range=LineRange(start=1, end=2), evidence="1: def add(a, b):")],
        confidence=0.9,
    )


def test_is_well_formed_diff_accepts_valid_unified_diff():
    assert stage4._is_well_formed_diff(_GOOD_DIFF)


def test_is_well_formed_diff_rejects_missing_hunk_header():
    assert not stage4._is_well_formed_diff("--- a/foo.py\n+++ b/foo.py\njust text\n")


def test_is_well_formed_diff_rejects_empty_string():
    assert not stage4._is_well_formed_diff("")


def test_build_prompt_includes_ticket_and_code_context():
    ticket_data = make_ticket_data(title="Null pointer on checkout", log_content="NPE at foo.py:1")

    prompt = stage4._build_prompt(ticket_data, make_classification(), _located_code(), None)

    assert "Null pointer on checkout" in prompt
    assert "NPE at foo.py:1" in prompt
    assert "def add(a, b):" in prompt
    assert "## Previous attempt" not in prompt


def test_build_prompt_includes_previous_attempt_section_on_retry():
    ticket_data = make_ticket_data()
    previous = VerificationResult(
        verification_status=VerificationStatus.FAIL,
        test_results=TestResults(tests_run=5, tests_passed=4, tests_failed=1, output="test_x FAILED"),
        container_log_url=None,
    )

    prompt = stage4._build_prompt(ticket_data, make_classification(), _located_code(), previous)

    assert "Previous attempt" in prompt
    assert "test_x FAILED" in prompt


def test_generate_patch_returns_result_on_first_valid_response(monkeypatch):
    monkeypatch.setattr(
        stage4,
        "_call_llm",
        lambda prompt, retry_note=None: {
            "diff": _GOOD_DIFF,
            "new_tests": _GOOD_DIFF,
            "rationale": "fixed the sign error",
        },
    )

    result = stage4.generate_patch(
        make_ticket_data(), make_classification(), _located_code(), make_config()
    )

    assert result.diff == _GOOD_DIFF
    assert result.rationale == "fixed the sign error"


def test_generate_patch_retries_once_on_malformed_diff(monkeypatch):
    calls = []

    def fake_call_llm(prompt, retry_note=None):
        calls.append(retry_note)
        if len(calls) == 1:
            return {"diff": "not a diff", "new_tests": "also not a diff", "rationale": "oops"}
        return {"diff": _GOOD_DIFF, "new_tests": _GOOD_DIFF, "rationale": "fixed it"}

    monkeypatch.setattr(stage4, "_call_llm", fake_call_llm)

    result = stage4.generate_patch(
        make_ticket_data(), make_classification(), _located_code(), make_config()
    )

    assert len(calls) == 2
    assert calls[1] is not None
    assert result.rationale == "fixed it"


def test_generate_patch_raises_after_second_malformed_response(monkeypatch):
    monkeypatch.setattr(
        stage4,
        "_call_llm",
        lambda prompt, retry_note=None: {"diff": "nope", "new_tests": "nope", "rationale": "oops"},
    )

    with pytest.raises(ValueError):
        stage4.generate_patch(make_ticket_data(), make_classification(), _located_code(), make_config())


def test_generate_patch_feeds_previous_attempt_into_prompt(monkeypatch):
    seen_prompts = []

    def fake_call_llm(prompt, retry_note=None):
        seen_prompts.append(prompt)
        return {"diff": _GOOD_DIFF, "new_tests": _GOOD_DIFF, "rationale": "retry fix"}

    monkeypatch.setattr(stage4, "_call_llm", fake_call_llm)
    previous = VerificationResult(
        verification_status=VerificationStatus.FAIL,
        test_results=TestResults(tests_run=1, tests_passed=0, tests_failed=1, output="assertion failed: xyz"),
        container_log_url=None,
    )

    stage4.generate_patch(
        make_ticket_data(), make_classification(), _located_code(), make_config(), previous
    )

    assert "assertion failed: xyz" in seen_prompts[0]
