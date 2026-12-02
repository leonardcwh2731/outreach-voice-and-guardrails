"""Separate hand-written sends from mail-merge blasts before learning a voice.

A sender's sent folder holds two different kinds of email. Personal notes are written to one
person. Mail-merges send the same body to hundreds of people with the name swapped in. The
merges usually outnumber the notes, so a voice learned from "all sent mail" is the campaign
voice: longer, more formal, signed off on its own line.

The test is empirical rather than keyword based. Normalise each body, drop the greeting (the
part a merge personalises), and take its opening words. Any opening that repeats
``min_repeats`` or more times is a template by definition. A keyword list cannot do this: it
misses typo variants of the same blast and new campaigns nobody added to the list.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Sequence

MIN_REPEATS = 3  # threshold from the production analysis
OPENING_WORDS = 8  # example value: the fingerprint window length chosen for this repo

_GREETING = re.compile(
    r"^\s*(hi|hey|hello|dear|good (morning|afternoon))\b[^\n.!?,:-]{0,40}[,!:\-]?\s*",
    re.IGNORECASE,
)
_QUOTE_START = re.compile(r"^(>|on .{0,80} wrote:|-+\s*original message)", re.IGNORECASE)
_NON_WORD = re.compile(r"[^a-z0-9' ]+")
_SPACE = re.compile(r"\s+")


def strip_quoted(body: str) -> str:
    """Cut the body at the first quoted-reply marker (``>`` line, "On ... wrote:")."""
    lines = (body or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    kept: List[str] = []
    for line in lines:
        if _QUOTE_START.match(line.strip()):
            break
        kept.append(line)
    return "\n".join(kept)


def normalize_body(body: str) -> str:
    """Lowercase, drop quoted history and the greeting, keep only words.

    The greeting is the part a mail-merge personalises ("Hi Dana," vs "Hi Omar,"), so it must
    go before two copies of the same blast can compare equal.
    """
    text = strip_quoted(body).strip()
    text = _GREETING.sub("", text, count=1)
    text = text.lower()
    text = _NON_WORD.sub(" ", text)
    return _SPACE.sub(" ", text).strip()


def opening_key(body: str, words: int = OPENING_WORDS) -> str:
    """The first ``words`` normalised words of a body: the fingerprint of a template."""
    return " ".join(normalize_body(body).split()[:words])


@dataclass
class TemplateSplit:
    """Result of :func:`split_templates`."""

    hand_written: List[dict] = field(default_factory=list)
    mail_merge: List[dict] = field(default_factory=list)
    template_counts: Dict[str, int] = field(default_factory=dict)

    @property
    def template_share(self) -> float:
        """Fraction of all sends that were mail-merges."""
        total = len(self.hand_written) + len(self.mail_merge)
        return len(self.mail_merge) / total if total else 0.0


def split_templates(
    sends: Iterable[dict],
    *,
    min_repeats: int = MIN_REPEATS,
    opening_words: int = OPENING_WORDS,
) -> TemplateSplit:
    """Split sends into hand-written notes and mail-merge copies.

    Args:
        sends: dicts with at least a ``body`` key.
        min_repeats: an opening seen this many times or more is a template.
        opening_words: how many normalised words form the fingerprint.

    Returns:
        A :class:`TemplateSplit`. Sends with an empty body are dropped.
    """
    rows = [s for s in sends if (s.get("body") or "").strip()]
    keys = [opening_key(s["body"], opening_words) for s in rows]
    counts = Counter(k for k in keys if k)
    templates = {k: c for k, c in counts.items() if c >= min_repeats}
    out = TemplateSplit(template_counts=dict(sorted(templates.items(), key=lambda kv: -kv[1])))
    for send, key in zip(rows, keys):
        (out.mail_merge if key in templates else out.hand_written).append(send)
    return out


def body_word_count(body: str) -> int:
    """Words in the body paragraphs (greeting, sign-off and quoted history excluded)."""
    from .shape import body_paragraphs

    return sum(len(p.split()) for p in body_paragraphs(strip_quoted(body)))


def median_words(sends: Sequence[dict]) -> float:
    """Median body length in words; 0.0 for an empty list."""
    lengths = [body_word_count(s.get("body", "")) for s in sends]
    return float(statistics.median(lengths)) if lengths else 0.0
