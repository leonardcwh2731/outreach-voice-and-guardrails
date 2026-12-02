"""Claude Sonnet via the Anthropic Messages API (used for drafting and voice profiling).

Env: ``ANTHROPIC_API_KEY`` (required), ``ANTHROPIC_MODEL`` (optional).
"""

from __future__ import annotations

import os
from typing import Dict, Optional, Tuple

from .http import request_json

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-sonnet-4-6"


def build_request(prompt: str, system: str, model: str, api_key: str,
                  max_tokens: int = 800) -> Tuple[str, Dict[str, str], dict]:
    """Return ``(url, headers, payload)`` for one Messages API call."""
    headers = {
        "x-api-key": api_key,
        "anthropic-version": API_VERSION,
        "content-type": "application/json",
    }
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system or "You write short, personal emails.",
        "messages": [{"role": "user", "content": prompt}],
    }
    return API_URL, headers, payload


def reply_text(response: dict) -> str:
    """Join the text blocks of a Messages API response."""
    blocks = (response or {}).get("content") or []
    return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")


class ClaudeSonnetLLM:
    """``LLMClient`` backed by Claude Sonnet."""

    def __init__(self, model: Optional[str] = None, api_key: Optional[str] = None) -> None:
        self.api_key = api_key or os.environ["ANTHROPIC_API_KEY"]
        self.model = model or os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL

    def complete(self, prompt: str, system: str = "") -> str:
        """Send the prompt and return the reply text."""
        url, headers, payload = build_request(prompt, system, self.model, self.api_key)
        return reply_text(request_json("POST", url, headers, payload))
