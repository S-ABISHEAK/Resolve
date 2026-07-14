"""Thin Anthropic SDK wrapper (SPEC.md §9).

Both Stage 2 (classify) and Stage 4 (generate, owned by Rohit) depend on
JSON-schema-constrained output, so this wrapper is shared infrastructure
rather than something either stage owns outright.
"""

from __future__ import annotations

import json
from typing import Any, Optional

import anthropic

DEFAULT_MODEL = "claude-opus-4-8"


class ClaudeClient:
    """Wraps the Anthropic Messages API for Resolve's LLM call sites."""

    def __init__(self, model: str = DEFAULT_MODEL, api_key: Optional[str] = None):
        self.model = model
        self._client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()

    def complete(
        self,
        system: str,
        user_content: str,
        max_tokens: int = 4096,
    ) -> str:
        """Return a plain-text completion for a single-turn prompt.

        Args:
            system: The system prompt.
            user_content: The user turn's content.
            max_tokens: Maximum tokens to generate.

        Returns:
            The concatenated text of the response's text blocks.
        """
        response = self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user_content}],
        )
        return "".join(block.text for block in response.content if block.type == "text")

    def complete_structured(
        self,
        system: str,
        user_content: str,
        schema: dict[str, Any],
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """Return a JSON-schema-constrained completion, parsed into a dict.

        Args:
            system: The system prompt.
            user_content: The user turn's content.
            schema: A JSON schema the response must conform to (must set
                ``additionalProperties: False`` and list ``required``
                fields per the API's structured-output constraints).
            max_tokens: Maximum tokens to generate.

        Returns:
            The parsed JSON object returned by the model.
        """
        response = self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user_content}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
        text = next(block.text for block in response.content if block.type == "text")
        return json.loads(text)
