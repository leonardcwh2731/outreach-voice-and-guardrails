"""Real adapters are tested through their pure request builders and parsers only.

An autouse fixture makes any attempt to open a URL fail, so no test can reach the network.
"""

from __future__ import annotations

import base64
import urllib.parse
import urllib.request

import pytest

from outreach_voice.adapters import anthropic_claude, gmail, supabase_ledger
from outreach_voice.adapters.fixtures import FixtureSentMail
from outreach_voice.llm import MockLLM, default_client

from .conftest import DATA


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def _blocked(*args, **kwargs):
        raise AssertionError("network access attempted in a test")

    monkeypatch.setattr(urllib.request, "urlopen", _blocked)


def test_claude_request_shape():
    url, headers, payload = anthropic_claude.build_request("Hi", "", "claude-sonnet-4-6", "k")
    assert url.endswith("/v1/messages")
    assert headers["x-api-key"] == "k" and "anthropic-version" in headers
    assert payload["messages"] == [{"role": "user", "content": "Hi"}]
    assert anthropic_claude.reply_text(
        {"content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}) == "ab"


def test_default_client_is_the_mock_without_a_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert isinstance(default_client(), MockLLM)


def test_gmail_query_excludes_drafts_and_decodes_plain_text():
    assert "in%3Asent" in gmail.list_url() and "drafts" in gmail.list_url()
    data = base64.urlsafe_b64encode(b"Hi Dana! Coffee soon?").decode().rstrip("=")
    message = {"payload": {
        "headers": [{"name": "Subject", "value": "Hello"}],
        "mimeType": "multipart/alternative",
        "parts": [{"mimeType": "text/html", "body": {"data": "PGI-"}},
                  {"mimeType": "text/plain", "body": {"data": data}}]}}
    assert gmail.to_send(message) == {"to": "", "subject": "Hello", "body": "Hi Dana! Coffee soon?"}


def test_supabase_select_and_insert_shapes():
    url = supabase_ledger.select_url("https://db.example.com", "s1", ["c1", "c2"])
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert query["sender"] == ["eq.s1"]
    assert query["contact_id"] == ['in.("c1","c2")']
    ins_url, extra = supabase_ledger.insert_request("https://db.example.com", [])
    assert "on_conflict=sender,contact_id,hook_key" in ins_url
    assert "ignore-duplicates" in extra["Prefer"]


def test_supabase_ledger_fails_open():
    ledger = supabase_ledger.SupabaseBurnLedger(url="https://db.example.com", key="k")
    assert ledger.burned_keys("s1", ["c1"]) == {}


def test_fixture_source_matches_gmail_shape():
    sends = FixtureSentMail(DATA / "sent_mail.json").sent_messages(limit=5)
    assert len(sends) == 5 and set(sends[0]) == {"to", "subject", "body"}
