from __future__ import annotations

import json
import re

import pytest

from outreach_voice.llm_json import extract_json, extract_json_dict

DOUBLE_ANSWER = (
    '{"phases": [{"key": "reply"}, {"key": "meeting"}]}\n'
    "Wait, I need to reconsider. The second message was not a meeting.\n"
    '{"phases": [{"key": "reply"}, {"key": "not_now"}]}'
)


def test_greedy_regex_fails_on_a_double_answer():
    # The bug this module exists to prevent: first "{" to last "}" spans both answers.
    match = re.search(r"\{.*\}", DOUBLE_ANSWER, re.DOTALL)
    with pytest.raises(json.JSONDecodeError):
        json.loads(match.group(0))


def test_last_complete_object_wins():
    out = extract_json_dict(DOUBLE_ANSWER)
    assert out == {"phases": [{"key": "reply"}, {"key": "not_now"}]}


def test_scan_resumes_after_a_value_not_inside_it():
    # A per-character scan would return the last NESTED dict, {"key": "not_now"}.
    out = extract_json_dict(DOUBLE_ANSWER)
    assert "phases" in out


def test_prefer_first_returns_the_opening_object():
    assert extract_json_dict(DOUBLE_ANSWER, prefer="first")["phases"][1]["key"] == "meeting"


def test_brace_inside_a_string_does_not_confuse_the_scan():
    reply = 'Here you go: {"note": "use {curly} braces", "ok": true} done.'
    assert extract_json_dict(reply) == {"note": "use {curly} braces", "ok": True}


def test_fenced_json_is_read():
    assert extract_json_dict('```json\n{"a": 1}\n```') == {"a": 1}


@pytest.mark.parametrize("reply", ["", "no json here", "{broken: ", None, 42, "{} {"])
def test_never_raises_and_returns_none_or_empty(reply):
    out = extract_json(reply)
    assert out in (None, {})


def test_dict_variant_rejects_a_bare_list():
    assert extract_json("[1, 2]") == [1, 2]
    assert extract_json_dict("[1, 2]") is None
