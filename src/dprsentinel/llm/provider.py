"""Pluggable LLM layer with strict offline default (LLM_MODE=none).

Hard Rules 3 & 4:
- Default mode is 'none'. Never switches mode automatically.
- LLM never decides pass/fail, severity, or matching.
- May only reword an already-rendered observation, always gated by the M6 grounding check.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Literal

LLMMode = Literal["none", "local", "remote"]


def get_llm_mode() -> LLMMode:
    raw = os.environ.get("LLM_MODE", "none").strip().lower()
    if raw in ("none", "local", "remote"):
        return raw  # type: ignore[return-value]
    return "none"


class LLMProvider:
    """Pluggable rewording provider (disabled by default)."""

    def __init__(
        self,
        mode: LLMMode | None = None,
        reword_fn: Callable[[str, dict], str] | None = None,
    ) -> None:
        self.mode: LLMMode = mode or get_llm_mode()
        self._reword_fn = reword_fn

    def reword_observation(self, template_text: str, context: dict) -> str | None:
        """Optionally reword an observation statement. Returns None when disabled or unavailable."""
        if self.mode == "none":
            return None
        if self._reword_fn is not None:
            return self._reword_fn(template_text, context)
        # Local/remote HTTP calls are intentionally opt-in via explicit LOCAL_LLM_URL / REMOTE_LLM_URL
        if self.mode == "local":
            endpoint = os.environ.get("LOCAL_LLM_URL", "").strip()
            if not endpoint:
                return None
            try:
                import requests

                resp = requests.post(
                    endpoint,
                    json={
                        "model": os.environ.get("LOCAL_LLM_MODEL", "llama3.1"),
                        "messages": [
                            {
                                "role": "system",
                                "content": (
                                    "Rewrite the following highway DPR audit observation clearly for an NHAI officer. "
                                    "Do NOT add, alter, or round any numbers, chainages, or code identifiers."
                                ),
                            },
                            {"role": "user", "content": template_text},
                        ],
                        "temperature": 0.0,
                    },
                    timeout=15,
                )
                resp.raise_for_status()
                data = resp.json()
                return str(data["choices"][0]["message"]["content"]).strip()
            except Exception:
                return None
        # Remote mode intentionally requires explicit custom reword_fn or user-configured gateway
        return None
