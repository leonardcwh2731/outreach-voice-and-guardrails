"""Read a sender's sent-mail samples with the Gmail API (read-only scope).

Env: ``GMAIL_ACCESS_TOKEN``, an OAuth2 access token for the sender's mailbox with the
``gmail.readonly`` scope. Token refresh is out of scope here.

Drafts are excluded by the query: a composed but unsent email is not the sender's voice.
"""

from __future__ import annotations

import base64
import os
import urllib.parse
from typing import Dict, Iterator, List, Optional

from .http import request_json

API_ROOT = "https://gmail.googleapis.com/gmail/v1/users/me"
SENT_QUERY = "in:sent -in:drafts"


def list_url(query: str = SENT_QUERY, max_results: int = 100,
             page_token: Optional[str] = None) -> str:
    """URL for ``users.messages.list``."""
    params = {"q": query, "maxResults": str(max_results)}
    if page_token:
        params["pageToken"] = page_token
    return f"{API_ROOT}/messages?{urllib.parse.urlencode(params)}"


def get_url(message_id: str) -> str:
    """URL for ``users.messages.get`` in full format."""
    return f"{API_ROOT}/messages/{urllib.parse.quote(message_id)}?format=full"


def _b64(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")


def decode_body(payload: dict) -> str:
    """The first ``text/plain`` part of a message payload, decoded."""
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        return _b64(payload["body"]["data"])
    for part in payload.get("parts") or []:
        text = decode_body(part)
        if text:
            return text
    return ""


def header(payload: dict, name: str) -> str:
    """A header value from a message payload (case-insensitive), or ``""``."""
    for h in payload.get("headers") or []:
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def to_send(message: dict) -> Dict[str, str]:
    """Map a Gmail message resource to this package's ``{to, subject, body}`` shape."""
    payload = message.get("payload") or {}
    return {"to": header(payload, "To"), "subject": header(payload, "Subject"),
            "body": decode_body(payload)}


class GmailSentMail:
    """Sent-mail source backed by the Gmail API."""

    def __init__(self, access_token: Optional[str] = None) -> None:
        token = access_token or os.environ["GMAIL_ACCESS_TOKEN"]
        self._headers = {"Authorization": f"Bearer {token}"}

    def _ids(self, limit: int) -> Iterator[str]:
        token, seen = None, 0
        while seen < limit:
            page = request_json("GET", list_url(page_token=token), self._headers) or {}
            for msg in page.get("messages") or []:
                yield msg["id"]
                seen += 1
                if seen >= limit:
                    return
            token = page.get("nextPageToken")
            if not token:
                return

    def sent_messages(self, limit: int = 500) -> List[dict]:
        """Up to ``limit`` sent messages as ``{to, subject, body}`` dicts."""
        return [to_send(request_json("GET", get_url(i), self._headers)) for i in self._ids(limit)]
