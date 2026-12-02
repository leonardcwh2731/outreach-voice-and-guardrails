from __future__ import annotations

from outreach_voice.drafting import DraftPipeline
from outreach_voice.llm import MockLLM
from outreach_voice.shape import ONE_LINER, STANDARD
from outreach_voice.signals import SignalBurnLedger


class SpyLLM(MockLLM):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.prompts = []

    def complete(self, prompt: str, system: str = "") -> str:
        self.prompts.append(prompt)
        return super().complete(prompt, system)


class GarbageLLM:
    def __init__(self):
        self.calls = 0

    def complete(self, prompt: str, system: str = "") -> str:
        self.calls += 1
        return "I would rather not."


def _pipe(llm, ledger=None, **kw):
    return DraftPipeline(llm, ledger or SignalBurnLedger(), "sender-1", "Alex", **kw)


def test_preview_never_burns_send_does(sample_contacts):
    ledger = SignalBurnLedger()
    pipe = _pipe(MockLLM(), ledger)
    result = pipe.draft_one(sample_contacts[0], STANDARD)
    assert ledger.count() == 0
    assert pipe.send(result) == 1
    assert ledger.count() == 1


def test_burned_signal_is_withheld_from_the_prompt(sample_contacts):
    contact = sample_contacts[0]
    first_summary = contact["signals"][0]["summary"]
    llm = SpyLLM()
    pipe = _pipe(llm)
    pipe.send(pipe.draft_one(contact, STANDARD))
    llm.prompts.clear()
    again = pipe.draft_one(contact, STANDARD)
    assert again.withheld_signals == 1
    assert all(first_summary not in p for p in llm.prompts)
    assert again.used_signals[0]["type"] == contact["signals"][1]["type"]


def test_shape_miss_gets_exactly_one_retry(sample_contacts):
    contact = sample_contacts[0]
    llm = MockLLM(quirks={contact["first_name"]: ["overlong"]})
    result = _pipe(llm).draft_one(contact, ONE_LINER)
    assert result.first_violations
    assert result.attempts == 2 and llm.calls == 2
    assert result.ok


def test_unparseable_reply_is_flagged_not_crashed(sample_contacts):
    llm = GarbageLLM()
    result = _pipe(llm).draft_one(sample_contacts[0], STANDARD)
    assert llm.calls == 2
    assert not result.ok and result.body == ""
    assert _pipe(llm).send(result) == 0


def test_guardrails_run_on_every_draft(sample_contacts):
    contact = sample_contacts[0]
    llm = MockLLM(quirks={contact["first_name"]: ["no_sell", "em_dash", "meaning_to"]})
    result = _pipe(llm).draft_one(contact, STANDARD)
    assert set(result.guardrails_applied) == {
        "em_dash", "no_sell_disclaimer", "meaning_to_reach_out"}
    assert "—" not in result.body and "pitch" not in result.body.lower()


def test_allowed_slots_flow_through_the_batch(sample_contacts):
    pipe = _pipe(MockLLM(), allowed_slots=(STANDARD,))
    assert {r.slot for r in pipe.draft_batch(sample_contacts, rotation=0)} == {STANDARD}
