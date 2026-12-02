from __future__ import annotations

from outreach_voice.llm import MockLLM
from outreach_voice.templates import split_templates
from outreach_voice.voice import (
    greeting_form,
    learn_voice,
    measure_voice,
    percentile,
    signoff_placement,
)


class GarbageLLM:
    def complete(self, prompt: str, system: str = "") -> str:
        return "Sorry, I cannot help with that."


def test_greeting_form_is_a_pattern_not_a_name():
    assert greeting_form("Hi Dana!\n\nBody.") == "Hi [First]!"
    assert greeting_form("Hey Omar -\n\nBody.") == "Hey [First] -"
    assert greeting_form("Body with no greeting.") == ""


def test_signoff_placement():
    assert signoff_placement("Hi Dana!\n\nCoffee soon? Talk soon! - Alex") == "inline"
    assert signoff_placement("Hello Dana,\n\nBody.\n\nBest,\nAlex") == "own_line"


def test_percentile_nearest_rank():
    assert percentile([10, 20, 30, 40, 50, 60, 70, 80, 90, 100], 90) == 90
    assert percentile([], 90) == 0.0


def test_hand_written_profile_differs_from_campaign_profile(sample_mail):
    split = split_templates(sample_mail["sends"])
    personal = measure_voice(split.hand_written)
    everything = measure_voice(sample_mail["sends"])
    assert personal.greeting == "Hi [First]!"
    assert personal.signoff == "inline"
    assert everything.signoff == "own_line"
    assert personal.median_words < everything.median_words


def test_learn_voice_reads_the_corrected_answer(sample_mail):
    split = split_templates(sample_mail["sends"])
    profile = learn_voice(split.hand_written, MockLLM(double_answer=True))
    assert profile.tone.startswith("warm")
    assert "formal" not in profile.tone


def test_bad_model_reply_keeps_the_measurements(sample_mail):
    split = split_templates(sample_mail["sends"])
    profile = learn_voice(split.hand_written, GarbageLLM())
    assert profile.tone == "" and profile.rules == []
    assert profile.median_words > 0


def test_too_few_samples_returns_none():
    assert learn_voice([{"body": "Hi Dana! Hello."}], MockLLM()) is None
