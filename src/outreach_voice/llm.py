"""LLM interface plus a deterministic mock adapter and an optional Anthropic adapter.

The pipeline only depends on :class:`LLMClient`. The mock reads structured fields out of the
prompt and writes a plausible draft, so the demo and tests run with no keys. It can be told to
reproduce known model habits (a "no pitch" disclaimer, em-dashes, an over-long body, a reply
that answers twice), which is how the guardrails are exercised end to end.
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, List, Optional

try:  # Python 3.8+ has Protocol in typing
    from typing import Protocol
except ImportError:  # pragma: no cover
    from typing_extensions import Protocol  # type: ignore


class LLMClient(Protocol):
    """Anything that turns a prompt into text."""

    def complete(self, prompt: str, system: str = "") -> str:
        """Return the model's raw reply."""
        ...


def _field(prompt: str, name: str) -> str:
    m = re.search(rf"^{name}:\s*(.*)$", prompt, re.MULTILINE)
    return m.group(1).strip() if m else ""


def _list_field(prompt: str, name: str) -> List[str]:
    m = re.search(rf"^{name}:\s*\n((?:- .*\n?)*)", prompt, re.MULTILINE)
    if not m:
        return []
    return [line[2:].strip() for line in m.group(1).splitlines() if line.startswith("- ")]


class MockLLM:
    """Deterministic stand-in for a model.

    Args:
        quirks: maps a contact's first name to habits the mock should show on the FIRST
            attempt for that contact: ``"no_sell"``, ``"em_dash"``, ``"meaning_to"``,
            ``"overlong"``. ``"overlong"`` is dropped on a retry, the others are not (they are
            the guardrails' job, not the retry's).
        double_answer: when True, voice replies contain a draft answer, prose second
            thoughts, and a corrected answer, like a real model sometimes does.
    """

    def __init__(self, quirks: Optional[Dict[str, List[str]]] = None,
                 double_answer: bool = True) -> None:
        self.quirks = quirks or {}
        self.double_answer = double_answer
        self.calls = 0

    def complete(self, prompt: str, system: str = "") -> str:
        """Dispatch on the ``TASK:`` line of the prompt."""
        self.calls += 1
        task = _field(prompt, "TASK")
        if task == "voice_profile":
            return self._voice(prompt)
        if task == "draft":
            return self._draft(prompt)
        return "{}"

    def _voice(self, prompt: str) -> str:
        greeting = _field(prompt, "MOST_COMMON_GREETING") or "Hi [First]!"
        first = {"tone": "formal and long-winded", "greeting": "Dear [First],",
                 "rules": ["Sign off on its own line."]}
        final = {
            "tone": "warm, brief, direct; sounds like a note to someone already known",
            "greeting": greeting,
            "rules": [
                "Open on one dated piece of shared history.",
                "One sentence of what you want, then a soft question.",
                "Put the sign-off on the same line as the last sentence.",
                "No company boilerplate; say something true and specific instead.",
            ],
        }
        if not self.double_answer:
            return json.dumps(final)
        return (
            f"{json.dumps(first)}\n\nWait, that does not match the samples: they are short "
            f"and casual. Let me correct that.\n\n```json\n{json.dumps(final)}\n```"
        )

    def _draft(self, prompt: str) -> str:
        name = _field(prompt, "CONTACT_FIRST_NAME") or "there"
        slot = _field(prompt, "SLOT") or "standard"
        sender = _field(prompt, "SENDER_FIRST_NAME") or "Me"
        history = _field(prompt, "SHARED_HISTORY") or "our last project together"
        hooks = _list_field(prompt, "HOOK_OPTIONS")
        retry = bool(_field(prompt, "RETRY_VIOLATIONS"))
        quirks = list(self.quirks.get(name, []))
        if retry and "overlong" in quirks:
            quirks.remove("overlong")

        hook_type, hook_text = "", ""
        if hooks:
            hook_type, _, hook_text = hooks[0].partition(":")
            hook_type, hook_text = hook_type.strip(), hook_text.strip()

        anchor = f"Been a while since {history}."
        if "meaning_to" in quirks:
            anchor = f"It has been a while since {history}, and I've been meaning to reconnect."
        news = f"Saw this come up: {hook_text.rstrip('.')}." if hook_text else ""
        news = news or "Hope the year has been good to you."
        if "em_dash" in quirks:
            news = news.rstrip(".") + " — great to see."
        ask = "Worth a quick call to catch up?"
        if "no_sell" in quirks:
            ask = "No pitch, just curious what you are working on next. " + ask
        recent = "We just wrapped a short film series for a hospitality brand."

        lead = anchor.rstrip(".")
        hook_clause = f"saw this come up: {hook_text.rstrip('.')}" if hook_text else ""
        joined_ask = f"{hook_clause}, worth a quick call?" if hook_clause else ask
        joined_ask = joined_ask[:1].upper() + joined_ask[1:]
        paras = {
            "one_liner": [f"{lead}, worth a quick call to catch up?"],
            "two_liner": [anchor, joined_ask],
            "standard": [anchor, news, ask],
            "fuller_intro": [anchor, news, recent, ask],
        }.get(slot, [anchor, news, ask])
        if "overlong" in quirks:
            paras = [p + " " + ("It was one of the projects I still point people to when "
                                "they ask what a good collaboration looks like, and the team "
                                "still talks about how smoothly the whole thing came "
                                "together.") for p in paras]

        body = f"Hi {name}!\n\n" + "\n\n".join(paras) + f" Talk soon! - {sender}"
        return json.dumps({"subject": f"Catching up, {name}", "body": body,
                           "hook": hook_type})


class AnthropicLLM:
    """Real adapter. Reads ``ANTHROPIC_API_KEY`` and optional ``ANTHROPIC_MODEL`` from env."""

    def __init__(self, model: Optional[str] = None) -> None:
        import anthropic  # imported lazily so the package has no hard dependency

        self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._model = model or os.environ.get("ANTHROPIC_MODEL") or "claude-sonnet-4-6"

    def complete(self, prompt: str, system: str = "") -> str:
        """Send one user message and return the text of the reply."""
        msg = self._client.messages.create(
            model=self._model,
            max_tokens=800,
            system=system or "You write short, personal emails.",
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(getattr(b, "text", "") for b in msg.content)


def default_client() -> LLMClient:
    """Anthropic adapter when a key is set, otherwise the mock."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return AnthropicLLM()
    return MockLLM()
