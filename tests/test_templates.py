from __future__ import annotations

from outreach_voice.templates import (
    median_words,
    normalize_body,
    opening_key,
    split_templates,
)

BLAST = "We just released our new studio reel with a year of brand work and launch films."


def _blast(name: str) -> dict:
    return {"body": f"Hello {name},\n\n{BLAST}\n\nBest,\nAlex"}


def test_greeting_is_dropped_so_merge_copies_match():
    assert opening_key(_blast("Dana")["body"]) == opening_key(_blast("Omar")["body"])


def test_opening_repeated_three_times_is_a_template():
    sends = [_blast(n) for n in ("Dana", "Omar", "Lee")] + [{"body": "Hi Kim! Quick one."}]
    split = split_templates(sends)
    assert len(split.mail_merge) == 3
    assert len(split.hand_written) == 1


def test_two_copies_are_not_enough():
    split = split_templates([_blast("Dana"), _blast("Omar")])
    assert split.mail_merge == []


def test_quoted_history_is_ignored():
    body = "Hi Dana!\n\nGreat to hear from you.\n\nOn Mon, someone wrote:\n> old text"
    assert "old text" not in normalize_body(body)


def test_empty_bodies_are_dropped():
    assert split_templates([{"body": ""}, {"body": "  "}]).hand_written == []


def test_sample_fixture_has_no_false_positives(sample_mail):
    split = split_templates(sample_mail["sends"])
    # every hand-written note in the fixture is addressed with a "quick hello" subject
    assert all("quick hello" in s["subject"] for s in split.hand_written)
    assert all("quick hello" not in s["subject"] for s in split.mail_merge)


def test_mail_merges_inflate_the_median(sample_mail):
    split = split_templates(sample_mail["sends"])
    assert median_words(sample_mail["sends"]) > 2 * median_words(split.hand_written)
