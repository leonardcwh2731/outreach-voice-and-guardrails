"""Tiny JSON-over-HTTPS helper shared by the real adapters (standard library only)."""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Dict, Optional


def request_json(method: str, url: str, headers: Dict[str, str],
                 payload: Optional[Any] = None, timeout: float = 30.0) -> Any:
    """Send one request and decode the JSON reply (``None`` for an empty body)."""
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        body = resp.read()
    return json.loads(body) if body else None
