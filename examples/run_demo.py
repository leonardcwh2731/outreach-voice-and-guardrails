"""End-to-end demo on synthetic fixtures. No API keys needed.

Mocks stand in for Claude Sonnet, the Gmail API and the Supabase ledger.

Run:  python examples/run_demo.py
"""

from __future__ import annotations

import json
import re
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from outreach_voice.adapters.fixtures import FixtureSentMail  # noqa: E402
from outreach_voice.drafting import DraftPipeline  # noqa: E402
from outreach_voice.llm import MockLLM  # noqa: E402
from outreach_voice.llm_json import extract_json_dict  # noqa: E402
from outreach_voice.shape import (  # noqa: E402
    FULLER_INTRO,
    SLOT_LABELS,
    STANDARD,
    assign_slots,  # noqa: E402
)
from outreach_voice.signals import SignalBurnLedger  # noqa: E402
from outreach_voice.templates import median_words, split_templates  # noqa: E402
from outreach_voice.voice import build_voice_prompt, learn_voice, measure_voice  # noqa: E402

DATA = ROOT / "data" / "sample"


def rule(title: str) -> None:
    print(f"\n== {title} " + "=" * max(0, 74 - len(title)))


def main() -> None:
    mail = json.loads((DATA / "sent_mail.json").read_text())
    contacts = json.loads((DATA / "contacts.json").read_text())
    quirks = json.loads((DATA / "mock_quirks.json").read_text())
    sender = mail["sender"]
    # Production reads these with the Gmail API (adapters/gmail.py); the demo uses fixtures.
    sends = FixtureSentMail(DATA / "sent_mail.json").sent_messages(limit=1000)

    rule("1. Split hand-written notes from mail-merges")
    split = split_templates(sends)
    print(f"sent emails:        {len(sends)}")
    print(f"mail-merge copies:  {len(split.mail_merge)} ({split.template_share:.0%})")
    print(f"hand-written notes: {len(split.hand_written)}")
    print("templates found (opening repeated 3+ times):")
    for opening, n in split.template_counts.items():
        print(f"  {n:>3}x  \"{opening} ...\"")
    print(f"median body words, all sent mail:      {median_words(sends):.0f}")
    print(f"median body words, hand-written only:  {median_words(split.hand_written):.0f}")

    rule("2. Voice profile: all mail vs hand-written only")
    everything = measure_voice(sends)
    llm = MockLLM(quirks=quirks)
    voice = learn_voice(split.hand_written, llm)
    assert voice is not None
    print(f"{'':22}{'all sent mail':<18}{'hand-written':<18}")
    print(f"{'greeting':22}{everything.greeting:<18}{voice.greeting:<18}")
    print(f"{'sign-off':22}{everything.signoff:<18}{voice.signoff:<18}")
    print(f"{'median words':22}{everything.median_words:<18.0f}{voice.median_words:<18.0f}")
    print(f"{'p90 words':22}{everything.p90_words:<18.0f}{voice.p90_words:<18.0f}")
    print(f"tone (LLM):  {voice.tone}")
    for r in voice.rules:
        print(f"  rule: {r}")

    rule("3. Parsing the model reply")
    reply = llm.complete(build_voice_prompt(voice, split.hand_written))
    print("the mock reply answers, reconsiders in prose, then answers again:")
    print(textwrap.indent(reply.strip()[:170] + " ...", "  | "))
    greedy = re.search(r"\{.*\}", reply, re.DOTALL)
    try:
        json.loads(greedy.group(0) if greedy else "")
        print("greedy regex:     parsed")
    except ValueError as exc:
        print(f"greedy regex:     FAILED ({type(exc).__name__}: {str(exc)[:40]}) -> data dropped")
    print(f"extract_json_dict: tone = \"{(extract_json_dict(reply) or {}).get('tone')}\"")

    rule("4. Draft a batch: slots, guardrails, shape check, one retry")
    print(f"total word ceiling for this sender: {voice.suggested_word_ceiling} (their p90)")
    ceiling = voice.suggested_word_ceiling  # sender's own p90, example policy
    ledger = SignalBurnLedger()  # SQLite here; Supabase Postgres in production
    pipe = DraftPipeline(llm, ledger, sender["id"], sender["first_name"], voice=voice,
                         max_total_words=ceiling)
    results = pipe.draft_batch(contacts, rotation=2)
    for res in results:
        print(f"\n-- {res.contact_name}  [asked {SLOT_LABELS[res.slot]}, "
              f"reads as {SLOT_LABELS.get(res.measured_slot, '?')}]  attempts={res.attempts}")
        if res.first_violations:
            print(f"   first attempt failed shape: {'; '.join(res.first_violations)}")
        if res.guardrails_applied:
            print(f"   stripped after generation:  {', '.join(res.guardrails_applied)}")
        hooks = ", ".join(s["type"] for s in res.used_signals) or "none"
        status = "fits" if res.ok else "still off after retry: kept, flagged for review"
        print(f"   hook used: {hooks}   final shape: {status}")
        print(textwrap.indent(res.body, "   | "))

    rule("5. Signal burn: preview burns nothing, send burns the hook")
    print(f"burned after drafting/preview: {ledger.count()}")
    for res in results:
        pipe.send(res)
    print(f"burned after sending {len(results)} emails: {ledger.count()}")
    again = pipe.draft_one(contacts[0], STANDARD)
    used = ", ".join(s["type"] for s in again.used_signals) or "none"
    print(f"re-draft for {again.contact_name}: {again.withheld_signals} signal withheld "
          f"from the prompt, new hook = {used}")

    rule("6. Per-sender allowed slots")
    # Fictional archetype: an agency-side production client who always lengthens short drafts.
    allowed = (STANDARD, FULLER_INTRO)
    print("default rotation:          "
          + ", ".join(SLOT_LABELS[s] for s in assign_slots(6, 0)))
    print("agency-side production client (standard + fuller only): "
          + ", ".join(SLOT_LABELS[s] for s in assign_slots(6, 0, allowed)))
    print(f"\nmock LLM calls: {llm.calls}   (demo output, synthetic data)")


if __name__ == "__main__":
    main()
