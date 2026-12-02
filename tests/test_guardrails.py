from __future__ import annotations

import pytest

from outreach_voice.guardrails import (
    STRIPPERS,
    apply_guardrails,
    find_banned,
    strip_em_dashes,
    strip_meaning_to_reach_out,
    strip_no_sell_disclaimers,
)

CORPUS = [
    "No pitch, just genuinely checking in.",
    "Hi Dana,\n\nNot looking to sell anything, just wanted to say congrats.\n\nTalk soon!",
    "Wanted to say congrats on the launch, not looking to sell anything.",
    "This isn't a sales email. Loved the new site.",
    "No pitch.",
    "We shipped the spring launch in 2023, and I've been meaning to reconnect ever since.",
    "I've been meaning to reach out, saw the news about your new role.",
    "I've been meaning to reach out.",
    "Saw the launch — looked great.\n— Alex",
    "Plain sentence with nothing to remove.",
    "",
]


@pytest.mark.parametrize(
    "text,expected",
    [
        ("No pitch, just genuinely checking in.", "Just genuinely checking in."),
        ("Not looking to sell anything, just wanted to say hi.", "Just wanted to say hi."),
        ("Wanted to say congrats, not looking to sell anything.", "Wanted to say congrats."),
        ("This isn't a sales email. Loved the new site.", "Loved the new site."),
        ("Great reel. I'm not here to pitch you. Coffee soon?", "Great reel. Coffee soon?"),
    ],
)
def test_no_sell_disclaimer_is_removed_and_rescue_clause_kept(text, expected):
    assert strip_no_sell_disclaimers(text) == expected


def test_genuine_sentence_about_selling_is_untouched():
    text = "We help studios sell more work. Happy to share how."
    assert strip_no_sell_disclaimers(text) == text


def test_meaning_to_keeps_the_dated_fact_before_it():
    text = "We shipped the spring launch in 2023, and I've been meaning to reconnect ever since."
    assert strip_meaning_to_reach_out(text) == "We shipped the spring launch in 2023."


def test_meaning_to_promotes_the_remainder():
    text = "I've been meaning to reach out, saw the news about your new role."
    assert strip_meaning_to_reach_out(text) == "Saw the news about your new role."


def test_em_dash_becomes_comma_but_signoff_dash_stays_a_hyphen():
    out = strip_em_dashes("Saw the launch — looked great.\n— Alex")
    assert out == "Saw the launch, looked great.\n- Alex"


def test_paragraph_breaks_survive_stripping():
    text = "Hi Dana,\n\nNo pitch, just checking in.\n\nCoffee soon?"
    assert strip_no_sell_disclaimers(text) == "Hi Dana,\n\nJust checking in.\n\nCoffee soon?"


@pytest.mark.parametrize("name,fn", STRIPPERS)
@pytest.mark.parametrize("text", CORPUS)
def test_every_stripper_is_idempotent(name, fn, text):
    once = fn(text)
    assert fn(once) == once


@pytest.mark.parametrize("name,fn", STRIPPERS)
@pytest.mark.parametrize("text", CORPUS)
def test_no_stripper_ever_empties_a_draft(name, fn, text):
    if text.strip():
        assert fn(text).strip()


def test_draft_that_is_only_a_disclaimer_is_kept_and_reported():
    result = apply_guardrails("No pitch.")
    assert result.text == "No pitch."
    assert result.remaining == ["no_sell_disclaimer"]


def test_pipeline_reports_what_it_changed():
    result = apply_guardrails("No pitch, just checking in — coffee soon?")
    assert set(result.applied) == {"em_dash", "no_sell_disclaimer"}
    assert find_banned(result.text) == []
