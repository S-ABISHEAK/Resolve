"""Stage 4 — Generate (SPEC.md §6, Stage 4).

Goal: produce a minimal patch and a regression test.

``resolve_cli.llm.client`` (Person A's module) does not exist yet, so
this stage talks to the `anthropic` SDK directly via a small internal
``_call_llm`` helper rather than blocking on it. Both ``diff`` and
``new_tests`` are unified diff text (see the note in stage5_verify.py)
so verification can apply them uniformly.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Optional

from resolve_cli.config import ResolveConfig
from resolve_cli.types import (
    Classification,
    GeneratedPatch,
    LocatedCode,
    TicketData,
    VerificationResult,
)

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "llm" / "prompts" / "generate_patch.md"
_DEFAULT_MODEL = os.environ.get("RESOLVE_LLM_MODEL", "claude-sonnet-5")
_MAX_TOKENS = 8192

_EMIT_PATCH_TOOL = {
    "name": "emit_patch",
    "description": "Emit the generated fix diff, regression test diff, and rationale.",
    "input_schema": {
        "type": "object",
        "properties": {
            "diff": {
                "type": "string",
                "description": "Unified diff with the minimal correct fix.",
            },
            "new_tests": {
                "type": "string",
                "description": "Unified diff adding at least one new regression test.",
            },
            "rationale": {
                "type": "string",
                "description": "One-paragraph explanation of the change, for a PR description.",
            },
        },
        "required": ["diff", "new_tests", "rationale"],
    },
}

_RETRY_NOTE = (
    "Your previous response did not contain well-formed unified diffs "
    "(each of `diff` and `new_tests` needs '--- a/...', '+++ b/...', and at "
    "least one '@@ ... @@' hunk header). Call emit_patch again with corrected diffs."
)


def generate_patch(
    ticket_data: TicketData,
    classification: Classification,
    located_code: LocatedCode,
    config: ResolveConfig,
    previous_attempt: Optional[VerificationResult] = None,
) -> GeneratedPatch:
    """Generate a minimal patch and regression test for the ticket.

    Args:
        ticket_data: The output of Stage 1.
        classification: The output of Stage 2.
        located_code: The output of Stage 3.
        config: The loaded Resolve configuration.
        previous_attempt: The prior Stage 5 verification result, when
            this call is a retry fed back after a failed verification
            (SPEC §6, Stage 5). ``None`` on the first attempt.

    Returns:
        A well-formed unified diff, the new regression test(s), and a
        rationale for the change.

    Raises:
        ValueError: If the LLM does not produce well-formed unified
            diffs after one corrective retry.
    """
    prompt = _build_prompt(ticket_data, classification, located_code, previous_attempt)

    result = _call_llm(prompt)
    if not (_is_well_formed_diff(result["diff"]) and _is_well_formed_diff(result["new_tests"])):
        result = _call_llm(prompt, retry_note=_RETRY_NOTE)

    if not (_is_well_formed_diff(result["diff"]) and _is_well_formed_diff(result["new_tests"])):
        raise ValueError(
            "LLM did not produce well-formed unified diffs for diff/new_tests after retry."
        )

    return GeneratedPatch(
        diff=result["diff"],
        new_tests=result["new_tests"],
        rationale=result["rationale"],
    )


def _build_prompt(
    ticket_data: TicketData,
    classification: Classification,
    located_code: LocatedCode,
    previous_attempt: Optional[VerificationResult],
) -> str:
    template = _PROMPT_PATH.read_text(encoding="utf-8")

    code_excerpts = (
        "\n\n".join(
            f"### {loc.path}:{loc.line_range.start}-{loc.line_range.end}\n\n{loc.evidence}"
            for loc in located_code.files
        )
        or "(no candidate locations)"
    )

    previous_attempt_section = ""
    if previous_attempt is not None:
        previous_attempt_section = (
            "\n## Previous attempt\n\n"
            "Your last patch failed verification. Test output:\n\n"
            f"```\n{previous_attempt.test_results.output}\n```\n"
        )

    return template.format(
        ticket_id=ticket_data.ticket_meta.ticket_id,
        category=classification.category.value if classification.category else "unknown",
        classification_confidence=f"{classification.confidence:.2f}",
        ticket_title=ticket_data.ticket_meta.title,
        human_context=ticket_data.human_context,
        log_content=ticket_data.log_content,
        code_excerpts=code_excerpts,
        previous_attempt_section=previous_attempt_section,
    )


def _call_llm(prompt: str, retry_note: Optional[str] = None) -> dict[str, Any]:
    import anthropic

    client = anthropic.Anthropic()
    messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
    if retry_note:
        messages.append({"role": "user", "content": retry_note})

    response = client.messages.create(
        model=_DEFAULT_MODEL,
        max_tokens=_MAX_TOKENS,
        tools=[_EMIT_PATCH_TOOL],
        tool_choice={"type": "tool", "name": "emit_patch"},
        messages=messages,
    )

    for block in response.content:
        if getattr(block, "type", None) == "tool_use" and block.name == "emit_patch":
            return block.input

    raise ValueError("LLM response did not include an emit_patch tool call.")


def _is_well_formed_diff(diff_text: str) -> bool:
    if not diff_text or not diff_text.strip():
        return False
    has_old_header = bool(re.search(r"^--- ", diff_text, re.MULTILINE))
    has_new_header = bool(re.search(r"^\+\+\+ ", diff_text, re.MULTILINE))
    has_hunk = bool(re.search(r"^@@ .* @@", diff_text, re.MULTILINE))
    return has_old_header and has_new_header and has_hunk
