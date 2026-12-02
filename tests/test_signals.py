from __future__ import annotations

from outreach_voice.signals import (
    SignalBurnLedger,
    drop_burned,
    hook_key,
    signals_used_by_draft,
)

JOB = {"type": "job_change", "date": "2026-11-10T09:00:00", "summary": "Joined Acme Studio"}
NEWS = {"type": "company_news", "date": "2026-10-01", "summary": "Acme Studio opened a store"}


def test_hook_key_is_stable_and_distinguishes_signals():
    assert hook_key(JOB) == "job_change|2026-11-10|Joined Acme Studio"
    assert hook_key(dict(JOB)) == hook_key(JOB)
    assert hook_key(JOB) != hook_key(NEWS)
    assert hook_key({}) == ""


def test_drop_burned_keeps_order():
    assert drop_burned([NEWS, JOB], {hook_key(NEWS)}) == [JOB]
    assert drop_burned([NEWS, JOB], set()) == [NEWS, JOB]


def test_compound_verdict_burns_every_named_type():
    used = signals_used_by_draft([JOB, NEWS], "job_change + company_news")
    assert used == [JOB, NEWS]


def test_unrecognised_verdict_burns_nothing():
    assert signals_used_by_draft([JOB, NEWS], "relationship history only") == []
    assert signals_used_by_draft([JOB, NEWS], "") == []


def test_ledger_record_is_idempotent_and_scoped_per_contact():
    ledger = SignalBurnLedger()
    assert ledger.record_send("s1", "c1", [JOB]) == 1
    assert ledger.record_send("s1", "c1", [JOB]) == 0
    burned = ledger.burned_keys("s1", ["c1", "c2"])
    assert burned == {"c1": {hook_key(JOB)}}


def test_ledger_fails_open_when_unreadable():
    ledger = SignalBurnLedger()
    ledger.record_send("s1", "c1", [JOB])
    ledger._db.close()
    assert ledger.burned_keys("s1", ["c1"]) == {}
