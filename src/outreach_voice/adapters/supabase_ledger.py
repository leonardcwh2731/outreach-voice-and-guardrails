"""Signal-burn ledger stored in Supabase Postgres, via its PostgREST API.

Env: ``SUPABASE_URL`` and ``SUPABASE_SERVICE_ROLE_KEY``. Table DDL is in :data:`DDL`.
Same contract as the SQLite ledger: reads fail open (nothing burned), writes are idempotent.
"""

from __future__ import annotations

import os
import urllib.parse
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..signals import hook_key
from .http import request_json

TABLE = "signal_burn"
DDL = """
create table if not exists signal_burn (
  sender text not null,
  contact_id text not null,
  hook_key text not null,
  signal_type text,
  surface text,
  sent_at timestamptz not null default now(),
  unique (sender, contact_id, hook_key)
);
"""


def _quote(value: str) -> str:
    return '"' + value.replace('"', '\\"') + '"'


def select_url(base: str, sender: str, contact_ids: List[str]) -> str:
    """PostgREST URL selecting burned keys for one sender and a batch of contacts."""
    ids = ",".join(_quote(c) for c in contact_ids)
    params = {
        "select": "contact_id,hook_key",
        "sender": f"eq.{sender}",
        "contact_id": f"in.({ids})",
    }
    return f"{base.rstrip('/')}/rest/v1/{TABLE}?{urllib.parse.urlencode(params)}"


def insert_request(base: str, rows: List[dict]) -> Tuple[str, Dict[str, str]]:
    """URL and extra headers for an idempotent bulk insert (duplicates ignored)."""
    url = f"{base.rstrip('/')}/rest/v1/{TABLE}?on_conflict=sender,contact_id,hook_key"
    return url, {"Prefer": "resolution=ignore-duplicates,return=representation"}


class SupabaseBurnLedger:
    """Production ledger. Interface matches ``outreach_voice.signals.SignalBurnLedger``."""

    def __init__(self, url: Optional[str] = None, key: Optional[str] = None) -> None:
        self.base = url or os.environ["SUPABASE_URL"]
        key = key or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        self._headers = {"apikey": key, "Authorization": f"Bearer {key}",
                         "Content-Type": "application/json"}

    def burned_keys(self, sender: str, contact_ids: Iterable[str]) -> Dict[str, Set[str]]:
        """``{contact_id: {hook_key}}``; ``{}`` on any error (fail open)."""
        ids = [c for c in contact_ids if c]
        if not ids or not sender:
            return {}
        out: Dict[str, Set[str]] = {}
        try:
            for i in range(0, len(ids), 100):  # keep the URL short
                rows = request_json("GET", select_url(self.base, sender, ids[i:i + 100]),
                                    self._headers) or []
                for r in rows:
                    out.setdefault(r["contact_id"], set()).add(r["hook_key"])
        except Exception:  # noqa: BLE001 - an outage must never empty the hook pool
            return {}
        return out

    def record_send(self, sender: str, contact_id: str, signals: Iterable[dict],
                    surface: str = "digest", when: Optional[datetime] = None) -> int:
        """Burn ``signals`` for one contact after a confirmed send; returns rows added."""
        stamp = (when or datetime.now(timezone.utc)).isoformat()
        rows = [{"sender": sender, "contact_id": contact_id, "hook_key": hook_key(s),
                 "signal_type": s.get("type"), "surface": surface, "sent_at": stamp}
                for s in signals if hook_key(s)]
        if not rows:
            return 0
        url, extra = insert_request(self.base, rows)
        added = request_json("POST", url, {**self._headers, **extra}, rows) or []
        return len(added)
