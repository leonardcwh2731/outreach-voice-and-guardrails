"""Deterministic strippers for phrases the model keeps writing and the sender never does.

A ban that lives only in the prompt drifts: the model is told not to write a phrase and
writes it anyway some fraction of the time. So each ban is stated in the prompt (that yields
better sentences) AND enforced here after generation (that makes it hold).

Every stripper follows the same contract:

* It deletes or unwraps. It never paraphrases, because a rewrite can change the meaning.
* A sentence that is only the banned phrase is dropped. A banned clause welded onto a real
  sentence is cut and the real part is kept (the "rescue clause").
* Untouched sentences pass through byte for byte.
* It is idempotent: running it twice gives the same text as running it once.
* It never returns an empty draft. If stripping would leave no words, the input is returned
  unchanged and :func:`find_banned` will still report the phrase, so the caller can
  regenerate instead of sending nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, List

_PARA_SPLIT = re.compile(r"(\n[ \t]*\n+)")
_SENT_SPLIT = re.compile(r"(?<=[.!?])(?=\s)")
_HAS_WORD = re.compile(r"[A-Za-z0-9]")


def _map_sentences(text: str, fn: Callable[[str], str]) -> str:
    """Apply ``fn`` to every sentence, keeping paragraph breaks; ``""`` from fn drops it."""
    parts = _PARA_SPLIT.split(text.replace("\r\n", "\n"))
    paras, seps = parts[0::2], parts[1::2]
    out: List[str] = []
    for i, para in enumerate(paras):
        kept = []
        for sent in _SENT_SPLIT.split(para):
            if not sent.strip():
                continue
            new = fn(sent)
            if new.strip():
                kept.append(new)
        joined = "".join(kept).strip()
        if joined:
            if out:
                out.append(seps[i - 1] if 0 < i <= len(seps) else "\n\n")
            out.append(joined)
    return "".join(out)


def _never_empty(original: str, stripped: str) -> str:
    """Return ``stripped`` unless it lost every word that ``original`` had."""
    if _HAS_WORD.search(original or "") and not _HAS_WORD.search(stripped or ""):
        return original
    return stripped


def _capitalise(sentence: str) -> str:
    lead = len(sentence) - len(sentence.lstrip())
    body = sentence[lead:]
    return sentence[:lead] + body[:1].upper() + body[1:] if body else sentence


def _end_with_period(clause: str) -> str:
    clause = clause.rstrip(" ,;:-")
    return clause if clause[-1:] in ".!?" else clause + "."


# --------------------------------------------------------------------------- em-dashes
_DASH = re.compile(r"[ \t]*[—–][ \t]*")


def strip_em_dashes(text: str) -> str:
    """Replace em and en dashes with the comma a person would type.

    A dash right after existing punctuation becomes a space. A dash at the start of a line
    (a bullet or a "- Sam" sign-off) becomes a plain hyphen.
    """
    if not text or ("—" not in text and "–" not in text):
        return text

    def _sub(m: re.Match) -> str:
        start = m.start()
        line_start = start == 0 or text[start - 1] == "\n"
        if line_start:
            return "- "
        before = text[:start].rstrip()
        if before.endswith((",", ".", "!", "?", ":", ";")):
            return " "
        return ", "

    out = _DASH.sub(_sub, text)
    out = re.sub(r",\s*,", ",", out)
    out = re.sub(r",\s*([.!?])", r"\1", out)
    return _never_empty(text, out)


# --------------------------------------------------------------- no-sell disclaimers
_NO_SELL_CORE = (
    r"(?:"
    r"(?:i'?m\s+|we'?re\s+|i\s+am\s+|we\s+are\s+)?not\s+(?:here\s+)?(?:looking\s+|trying\s+)?"
    r"to\s+(?:sell|pitch)\b[^.!?;,]*"
    r"|(?:i'?m\s+|we'?re\s+)?not\s+(?:pitching|selling)\b[^.!?;,]*"
    r"|no\s+(?:sales\s+)?pitch(?:\s+here)?\b"
    r"|not\s+a\s+(?:sales\s+)?pitch\b"
    r"|(?:this|it)\s+(?:isn'?t|is\s+not)\s+a\s+(?:sales\s+)?(?:pitch|email)\b[^.!?;,]*"
    r"|nothing\s+to\s+sell\b[^.!?;,]*"
    r"|no\s+agenda(?:\s+here)?\b"
    r")"
)
_NO_SELL_WHOLE = re.compile(
    r"^\s*(?:so\s+|and\s+|but\s+)?" + _NO_SELL_CORE + r"[\s.!,]*$", re.IGNORECASE
)
_NO_SELL_LEADING = re.compile(
    r"^(\s*)(?:so\s+|and\s+|but\s+)?" + _NO_SELL_CORE + r"\s*[,;:\-]+\s*(?=\S)", re.IGNORECASE
)
_NO_SELL_TRAILING = re.compile(
    r"\s*[,;:\-]+\s*(?:and\s+|but\s+)?" + _NO_SELL_CORE + r"\s*(?=[.!?]|$)", re.IGNORECASE
)
_NO_SELL_MARKERS = ("sell", "pitch", "sales", "agenda")


def _no_sell_sentence(sent: str) -> str:
    if _NO_SELL_WHOLE.match(sent):
        return ""
    new = _NO_SELL_LEADING.sub(r"\1", sent)
    new = _NO_SELL_TRAILING.sub("", new)
    if new == sent:
        return sent
    return _capitalise(new) if new.strip() else ""


def strip_no_sell_disclaimers(text: str) -> str:
    """Remove "not looking to sell anything" style disclaimers.

    Naming the objection invites it: the disclaimer is often the only thing in the note that
    frames it as a sale. The disclaimer usually arrives with a rescue clause, which is kept:
    ``"No pitch, just checking in."`` becomes ``"Just checking in."``. A real sentence about
    selling ("We help studios sell more work.") is untouched.
    """
    if not text or not any(m in text.lower() for m in _NO_SELL_MARKERS):
        return text
    return _never_empty(text, _map_sentences(text, _no_sell_sentence))


# --------------------------------------------------- "I've been meaning to reach out"
_MEANING = re.compile(
    r"(?:\b(?:i'?ve|i\s+have|we'?ve|we\s+have)\s+)?\b(?:been|was)\s+(?:meaning|wanting)\s+to\b"
    r"[^,.!?;\-]*"
    r"|(?:\bi\s+)?\bmeant\s+to\s+(?:reach|circle|reconnect|write|check)\b[^,.!?;\-]*",
    re.IGNORECASE,
)
_TRAILING_CONJ = re.compile(r"[\s,;:\-]*(?:\b(?:and|but|so)\s*)?$", re.IGNORECASE)
_REST = re.compile(r"^\s*(?:,|\s-\s)\s*(?:(?:and|but|so)\s+)?(.+)$", re.DOTALL)


def _meaning_sentence(sent: str) -> str:
    m = _MEANING.search(sent)
    if not m:
        return sent
    lead_ws = sent[: len(sent) - len(sent.lstrip())]
    trail_ws = sent[len(sent.rstrip()):]
    prefix = _TRAILING_CONJ.sub("", sent[: m.start()]).strip()
    rest_m = _REST.match(sent[m.end():].rstrip())
    rest = rest_m.group(1).strip() if rest_m else ""
    pieces = []
    if len(prefix.split()) >= 4:
        pieces.append(_end_with_period(prefix))
    if len(rest.split()) >= 3 and not _MEANING.search(rest):
        pieces.append(_end_with_period(rest[:1].upper() + rest[1:]))
    if not pieces:
        return ""
    return lead_ws + " ".join(pieces) + trail_ws


def strip_meaning_to_reach_out(text: str) -> str:
    """Remove "I've been meaning to reach out" and its variants.

    The dated fact before the clause is kept ("We shipped the spring launch in 2023, and I've
    been meaning to reconnect." becomes "We shipped the spring launch in 2023."), and a real
    remainder after it is promoted to its own sentence.
    """
    if not text or not _MEANING.search(text):
        return text
    return _never_empty(text, _map_sentences(text, _meaning_sentence))


# ------------------------------------------------------------------------- pipeline
STRIPPERS = (
    ("em_dash", strip_em_dashes),
    ("no_sell_disclaimer", strip_no_sell_disclaimers),
    ("meaning_to_reach_out", strip_meaning_to_reach_out),
)


def find_banned(text: str) -> List[str]:
    """Names of banned patterns still present in ``text``."""
    hits = []
    low = text or ""
    if "—" in low or "–" in low:
        hits.append("em_dash")
    if re.search(_NO_SELL_CORE, low, re.IGNORECASE):
        hits.append("no_sell_disclaimer")
    if _MEANING.search(low):
        hits.append("meaning_to_reach_out")
    return hits


@dataclass
class GuardrailResult:
    """Output of :func:`apply_guardrails`."""

    text: str
    applied: List[str] = field(default_factory=list)
    remaining: List[str] = field(default_factory=list)


def apply_guardrails(text: str) -> GuardrailResult:
    """Run every stripper in order and report which ones changed the text."""
    applied = []
    current = text or ""
    for name, fn in STRIPPERS:
        new = fn(current)
        if new != current:
            applied.append(name)
            current = new
    return GuardrailResult(text=current, applied=applied, remaining=find_banned(current))
