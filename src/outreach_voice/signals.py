"""Signal identity and the signal-burn ledger.

A signal (a job change, a company announcement, a recent post) gives an email its reason to
exist. Reusing the same signal for the same contact produces the same email twice, so a
signal is "burned" the moment an email built on it is sent, and never offered again for that
contact.

Two choices matter:

* The ledger is written on SEND, never on selection or preview. Generating three previews
  must not spend nine signals nobody read.
* A burned signal is WITHHELD from the prompt, not merely flagged in it. A model told "do not
  reuse this" can still see it and sometimes takes it anyway; it cannot use what it never
  sees.

Every lookup fails open: if the ledger cannot be read, nothing is treated as burned. An
outage should cost repeated copy at worst, never an empty hook pool.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Set

try:
    from typing import Protocol
except ImportError:  # pragma: no cover
    from typing_extensions import Protocol  # type: ignore


def hook_key(signal: dict) -> str:
    """Stable identity for one signal: ``type|date|first 60 chars of summary``.

    Signal lists are rebuilt on every refresh, so a list index would point at a different
    signal next time. This key survives a re-detection of the same signal and still tells two
    signals of the same type apart.
    """
    if not isinstance(signal, dict):
        return ""
    stype = str(signal.get("type") or "").strip()
    date = str(signal.get("date") or "")[:10]
    text = str(signal.get("summary") or "").strip()[:60]
    if not (stype or date or text):
        return ""
    return f"{stype}|{date}|{text}"


def drop_burned(signals: Optional[Iterable[dict]], burned: Optional[Set[str]]) -> List[dict]:
    """Signals still usable as a hook, in their original order."""
    usable = [s for s in (signals or []) if isinstance(s, dict)]
    if not burned:
        return usable
    return [s for s in usable if hook_key(s) not in burned]


def signals_used_by_draft(signals: Iterable[dict], hook_text: str) -> List[dict]:
    """Recover which signals a draft leaned on from the model's free-text verdict.

    The model reports its hook as prose ("job_change + company_news"), not as a pointer. A
    signal counts as used when its ``type`` appears in that text. Every named type is burned:
    over-burning costs one hookless email later, under-burning repeats the copy. A verdict
    naming no known type burns nothing rather than guessing.
    """
    blob = (hook_text or "").lower()
    if not blob.strip():
        return []
    return [
        s
        for s in signals
        if isinstance(s, dict) and s.get("type") and str(s["type"]).lower() in blob
    ]


class BurnLedger(Protocol):
    """What the draft pipeline needs from a ledger (SQLite here, Supabase in production)."""

    def burned_keys(self, sender: str, contact_ids: Iterable[str]) -> Dict[str, Set[str]]:
        """Burned hook keys per contact; must fail open."""
        ...

    def record_send(self, sender: str, contact_id: str, signals: Iterable[dict],
                    surface: str = "digest", when: Optional[datetime] = None) -> int:
        """Burn signals after a confirmed send."""
        ...


class SignalBurnLedger:
    """SQLite-backed ledger of (sender, contact, signal) triples that have been sent.

    Uses an in-memory database by default. The unique key makes a re-send idempotent.
    """

    def __init__(self, path: str = ":memory:") -> None:
        self._db = sqlite3.connect(path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS signal_burn ("
            " sender TEXT NOT NULL, contact_id TEXT NOT NULL, hook_key TEXT NOT NULL,"
            " signal_type TEXT, surface TEXT, sent_at TEXT NOT NULL,"
            " UNIQUE (sender, contact_id, hook_key))"
        )
        self._db.commit()

    def burned_keys(self, sender: str, contact_ids: Iterable[str]) -> Dict[str, Set[str]]:
        """``{contact_id: {hook_key, ...}}`` for the given contacts; ``{}`` on any error."""
        ids = [c for c in contact_ids if c]
        if not ids or not sender:
            return {}
        try:
            marks = ",".join("?" for _ in ids)
            rows = self._db.execute(
                f"SELECT contact_id, hook_key FROM signal_burn "
                f"WHERE sender = ? AND contact_id IN ({marks})",
                [sender, *ids],
            ).fetchall()
        except sqlite3.Error:
            return {}
        out: Dict[str, Set[str]] = {}
        for contact_id, key in rows:
            out.setdefault(contact_id, set()).add(key)
        return out

    def record_send(
        self,
        sender: str,
        contact_id: str,
        signals: Iterable[dict],
        surface: str = "digest",
        when: Optional[datetime] = None,
    ) -> int:
        """Burn ``signals`` for one contact. Call only after a real send succeeds.

        Returns the number of newly burned signals (already-burned ones are ignored).
        """
        stamp = (when or datetime.now(timezone.utc)).isoformat()
        added = 0
        for sig in signals:
            key = hook_key(sig)
            if not key:
                continue
            cur = self._db.execute(
                "INSERT OR IGNORE INTO signal_burn "
                "(sender, contact_id, hook_key, signal_type, surface, sent_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (sender, contact_id, key, sig.get("type"), surface, stamp),
            )
            added += cur.rowcount
        self._db.commit()
        return added

    def count(self) -> int:
        """Total burned (sender, contact, signal) rows."""
        return int(self._db.execute("SELECT COUNT(*) FROM signal_burn").fetchone()[0])
