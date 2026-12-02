"""The draft pipeline: slot, prompt, generate, strip, check shape, retry once, send.

Order of operations for one contact:

1. Drop signals already burned for this contact, so the model never sees them.
2. Build the prompt with the sender's voice, the assigned length slot and the usable hooks.
3. Generate and parse the reply with the robust JSON extractor.
4. Apply the deterministic guardrails (banned phrases).
5. Check the shape against the slot and the sender's total word ceiling.
6. On a shape miss, retry ONCE with the violations listed. A second miss is kept and flagged:
   a slightly off real email beats no email.

Signals are burned only by :meth:`DraftPipeline.send`, never by drafting or previewing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from .guardrails import apply_guardrails
from .llm import LLMClient
from .llm_json import extract_json_dict
from .shape import SLOT_GUIDANCE, assign_slots, check_shape, slot_of_draft
from .signals import SignalBurnLedger, drop_burned, signals_used_by_draft
from .voice import VoiceProfile

# example prompt, simplified
DRAFT_PROMPT = """TASK: draft
Write one short reconnection email from {sender} to {contact}, in {sender}'s voice.

VOICE_TONE: {tone}
VOICE_RULES:
{rules}
GREETING_FORM: {greeting}
SLOT: {slot}
SLOT_SHAPE: {slot_guidance}
WORD_CEILING: {ceiling}
SENDER_FIRST_NAME: {sender}
CONTACT_FIRST_NAME: {contact}
SHARED_HISTORY: {history}
HOOK_OPTIONS:
{hooks}
Never write: em-dashes, "not looking to sell", "no pitch", "I've been meaning to reach out".
{retry}
Return JSON: {{"subject": "...", "body": "...", "hook": "<signal type you used, or none>"}}
"""


@dataclass
class DraftResult:
    """One drafted email and everything that happened to it."""

    contact_id: str
    contact_name: str
    slot: str
    subject: str = ""
    body: str = ""
    measured_slot: str = ""
    attempts: int = 0
    first_violations: List[str] = field(default_factory=list)
    violations: List[str] = field(default_factory=list)
    guardrails_applied: List[str] = field(default_factory=list)
    withheld_signals: int = 0
    used_signals: List[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when the final draft fits its slot and has a body."""
        return bool(self.body) and not self.violations


def build_draft_prompt(
    contact: dict,
    slot: str,
    voice: Optional[VoiceProfile],
    hooks: Sequence[dict],
    sender: str,
    ceiling: int = 0,
    violations: Optional[Sequence[str]] = None,
) -> str:
    """Render :data:`DRAFT_PROMPT` for one contact. Burned signals must already be removed."""
    hook_lines = "\n".join(f"- {h.get('type')}: {h.get('summary')}" for h in hooks) or "- none"
    rules = "\n".join(f"- {r}" for r in (voice.rules if voice else [])) or "- none"
    retry = ""
    if violations:
        retry = "RETRY_VIOLATIONS: " + "; ".join(violations)
    return DRAFT_PROMPT.format(
        sender=sender,
        contact=contact.get("first_name", ""),
        tone=voice.tone if voice else "",
        rules=rules,
        greeting=voice.greeting if voice else "",
        slot=slot,
        slot_guidance=SLOT_GUIDANCE.get(slot, ""),
        ceiling=ceiling or "none",
        history=contact.get("shared_history", ""),
        hooks=hook_lines,
        retry=retry,
    )


class DraftPipeline:
    """Drafts a batch of emails for one sender and burns hooks on real send."""

    def __init__(
        self,
        llm: LLMClient,
        ledger: SignalBurnLedger,
        sender_id: str,
        sender_first_name: str,
        voice: Optional[VoiceProfile] = None,
        allowed_slots: Optional[Sequence[str]] = None,
        max_total_words: int = 0,
    ) -> None:
        self.llm = llm
        self.ledger = ledger
        self.sender_id = sender_id
        self.sender_first_name = sender_first_name
        self.voice = voice
        self.allowed_slots = list(allowed_slots) if allowed_slots else None
        self.max_total_words = max_total_words

    def _attempt(self, contact: dict, slot: str, hooks: Sequence[dict],
                 violations: Optional[Sequence[str]]) -> dict:
        prompt = build_draft_prompt(contact, slot, self.voice, hooks, self.sender_first_name,
                                    self.max_total_words, violations)
        return extract_json_dict(self.llm.complete(prompt)) or {}

    def draft_one(self, contact: dict, slot: str) -> DraftResult:
        """Draft one email for ``contact`` in ``slot`` (one retry on a shape miss)."""
        burned = self.ledger.burned_keys(self.sender_id, [contact["id"]]).get(contact["id"], set())
        signals = contact.get("signals") or []
        hooks = drop_burned(signals, burned)
        result = DraftResult(contact_id=contact["id"], contact_name=contact.get("name", ""),
                             slot=slot, withheld_signals=len(signals) - len(hooks))
        violations: Optional[List[str]] = None
        for attempt in (1, 2):
            reply = self._attempt(contact, slot, hooks, violations)
            result.attempts = attempt
            body = str(reply.get("body") or "")
            if not body:
                violations = ["reply had no parsable JSON body"]
            else:
                cleaned = apply_guardrails(body)
                result.subject = str(reply.get("subject") or "")
                result.body = cleaned.text
                result.guardrails_applied = sorted(set(result.guardrails_applied)
                                                   | set(cleaned.applied))
                result.used_signals = signals_used_by_draft(hooks, str(reply.get("hook") or ""))
                violations = check_shape(cleaned.text, slot, self.max_total_words)
                violations += [f"banned phrase left: {b}" for b in cleaned.remaining]
            if attempt == 1:
                result.first_violations = list(violations)
            if not violations:
                break
        result.violations = list(violations or [])
        result.measured_slot = slot_of_draft(result.body)
        return result

    def draft_batch(self, contacts: Sequence[dict], rotation: int) -> List[DraftResult]:
        """Draft every contact, rotating length slots across the batch."""
        slots = assign_slots(len(contacts), rotation, self.allowed_slots)
        return [self.draft_one(c, s) for c, s in zip(contacts, slots)]

    def send(self, result: DraftResult, surface: str = "digest") -> int:
        """Mark a draft as sent and burn the signals it used. Returns signals burned.

        Call this only after the email transport confirms delivery. Previews never call it.
        """
        if not result.body:
            return 0
        return self.ledger.record_send(self.sender_id, result.contact_id,
                                       result.used_signals, surface=surface)
