"""Measure a sender's voice from hand-written sends, then summarise it with an LLM.

The numbers come from code, not from the model: greeting form, where the sign-off sits,
median and 90th-percentile body length, and paragraph count. The model is only asked to name
the tone and turn the measurements into a few rules, and its reply is parsed with
:func:`outreach_voice.llm_json.extract_json_dict`.

Always pass hand-written sends (see :mod:`outreach_voice.templates`). A profile measured on
mail-merges describes the campaign, not the person.
"""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from .llm import LLMClient
from .llm_json import extract_json_dict
from .shape import body_paragraphs
from .templates import strip_quoted

_GREETING = re.compile(r"^\s*(hi|hey|hello|dear)\s+[A-Z][A-Za-z'\-]*\s*([,!:\-]?)", re.IGNORECASE)
_SIGNOFF_WORDS = ("talk soon", "best", "thanks", "cheers", "speak soon", "warmly", "regards")


def greeting_form(body: str) -> str:
    """The greeting as a pattern, e.g. ``"Hi [First]!"``; ``""`` when there is none."""
    m = _GREETING.match(strip_quoted(body))
    if not m:
        return ""
    word = m.group(1).capitalize()
    punct = m.group(2)
    return f"{word} [First]{' -' if punct == '-' else punct}"


def signoff_placement(body: str) -> str:
    """``"inline"`` (on the last sentence's line), ``"own_line"``, or ``"none"``."""
    lines = [ln.strip() for ln in strip_quoted(body).splitlines() if ln.strip()]
    for line in reversed(lines[-3:]):
        low = line.lower()
        for word in _SIGNOFF_WORDS:
            if low.startswith(word):
                return "own_line"
            if f" {word}" in low:
                return "inline"
    return "none"


def percentile(values: Sequence[float], pct: float) -> float:
    """Nearest-rank percentile; 0.0 for an empty list."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return float(ordered[rank - 1])


@dataclass
class VoiceProfile:
    """What a sender's personal notes look like, plus LLM-written tone and rules."""

    sample_size: int
    greeting: str
    signoff: str
    median_words: float
    p90_words: float
    median_paragraphs: float
    tone: str = ""
    rules: List[str] = field(default_factory=list)

    @property
    def suggested_word_ceiling(self) -> int:
        """A total-words ceiling for drafts: the sender's own p90 (example policy)."""
        return int(self.p90_words)


def measure_voice(sends: Sequence[dict]) -> VoiceProfile:
    """Compute the deterministic half of a profile from ``sends`` (dicts with ``body``)."""
    bodies = [s.get("body", "") for s in sends if (s.get("body") or "").strip()]
    words = [sum(len(p.split()) for p in body_paragraphs(b)) for b in bodies]
    paras = [len(body_paragraphs(b)) for b in bodies]
    greetings = Counter(g for g in (greeting_form(b) for b in bodies) if g)
    signoffs = Counter(signoff_placement(b) for b in bodies)
    return VoiceProfile(
        sample_size=len(bodies),
        greeting=greetings.most_common(1)[0][0] if greetings else "",
        signoff=signoffs.most_common(1)[0][0] if signoffs else "none",
        median_words=float(statistics.median(words)) if words else 0.0,
        p90_words=percentile(words, 90),
        median_paragraphs=float(statistics.median(paras)) if paras else 0.0,
    )


# example prompt, simplified
VOICE_PROMPT = """TASK: voice_profile
You are describing how one person writes short personal emails.
Use only the measurements and samples below. Do not invent habits.

MOST_COMMON_GREETING: {greeting}
SIGNOFF_PLACEMENT: {signoff}
MEDIAN_BODY_WORDS: {median}
P90_BODY_WORDS: {p90}

SAMPLES:
{samples}

Return JSON: {{"tone": "<one line>", "greeting": "<pattern>", "rules": ["<rule>", ...]}}
"""


def build_voice_prompt(profile: VoiceProfile, sends: Sequence[dict], max_samples: int = 5) -> str:
    """Fill :data:`VOICE_PROMPT` with the measurements and a few sample bodies."""
    samples = "\n---\n".join(s.get("body", "").strip() for s in list(sends)[:max_samples])
    return VOICE_PROMPT.format(
        greeting=profile.greeting or "none",
        signoff=profile.signoff,
        median=int(profile.median_words),
        p90=int(profile.p90_words),
        samples=samples,
    )


def learn_voice(sends: Sequence[dict], llm: LLMClient,
                min_samples: int = 2) -> Optional[VoiceProfile]:
    """Measure ``sends`` and ask ``llm`` for tone and rules.

    Returns ``None`` when there are fewer than ``min_samples`` sends. If the model's reply has
    no decodable JSON, the measured profile is returned without tone or rules, so a bad reply
    never wipes out what code could measure.
    """
    if len(sends) < min_samples:
        return None
    profile = measure_voice(sends)
    reply = llm.complete(build_voice_prompt(profile, sends))
    data = extract_json_dict(reply) or {}
    profile.tone = str(data.get("tone") or "")
    rules = data.get("rules")
    profile.rules = [str(r) for r in rules] if isinstance(rules, list) else []
    return profile
