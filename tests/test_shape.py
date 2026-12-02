from __future__ import annotations

from outreach_voice.shape import (
    FULLER_INTRO,
    LENGTH_SLOTS,
    ONE_LINER,
    STANDARD,
    TWO_LINER,
    assign_slots,
    body_paragraphs,
    check_shape,
    restrict_slot,
    slot_of_draft,
)

STANDARD_DRAFT = (
    "Hi Dana!\n\nBeen a while since the spring launch.\n\nSaw the new store opening.\n\n"
    "Worth a quick call? Talk soon! - Alex"
)


def test_greeting_and_inline_signoff_are_not_body():
    paras = body_paragraphs(STANDARD_DRAFT)
    assert len(paras) == 3
    assert not paras[-1].endswith("Alex")


def test_crlf_does_not_collapse_paragraphs():
    assert len(body_paragraphs(STANDARD_DRAFT.replace("\n", "\r\n"))) == 3


def test_own_line_signoff_block_is_dropped():
    draft = "Hi Dana,\n\nOne line here.\n\nBest,\nAlex"
    assert body_paragraphs(draft) == ["One line here."]


def test_fitting_draft_has_no_violations():
    assert check_shape(STANDARD_DRAFT, STANDARD) == []


def test_word_ceiling_catches_legal_paragraphs_that_add_up():
    para = " ".join(["word"] * 30) + "."
    draft = f"Hi Dana!\n\n{para}\n\n{para}\n\n{para}"
    assert check_shape(draft, STANDARD) == []            # every paragraph is legal
    problems = check_shape(draft, STANDARD, max_total_words=80)
    assert any("90 words" in p for p in problems)


def test_wrong_paragraph_count_is_reported():
    assert any("paragraph" in p for p in check_shape(STANDARD_DRAFT, TWO_LINER))


def test_unknown_slot_or_empty_draft_never_blocks():
    assert check_shape(STANDARD_DRAFT, "mystery") == []
    assert check_shape("", STANDARD) == []


def test_label_is_measured_from_the_text():
    assert slot_of_draft(STANDARD_DRAFT) == STANDARD
    assert slot_of_draft("Hi Dana!\n\nBeen a while. Coffee soon?") == ONE_LINER


def test_restricted_sender_still_rotates():
    allowed = (STANDARD, FULLER_INTRO)
    picks = {restrict_slot(ONE_LINER, r, allowed) for r in range(4)}
    assert picks == set(allowed)
    assert restrict_slot(STANDARD, 0, allowed) == STANDARD


def test_assign_slots_varies_and_respects_allowed():
    assert assign_slots(4, 0) == list(LENGTH_SLOTS)
    batch = assign_slots(6, 1, (TWO_LINER, STANDARD))
    assert set(batch) == {TWO_LINER, STANDARD}
    assert all(a != b for a, b in zip(batch, batch[1:]))
