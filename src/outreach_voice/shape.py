"""Length slots and the shape check that enforces them in code.

Telling a model "keep it short" produces one length for every email. Instead each draft is
assigned one of four slots, and the result is measured against the slot's shape. A draft that
misses gets one retry with the violations listed.

Two extra controls, both off by default:

* ``max_total_words``: the per-paragraph caps cannot see the whole body. Three legal
  paragraphs can still add up to twice what the sender really writes.
* per-sender allowed slots: some senders always rewrite a two-liner into a longer note. For
  them the tight slots cost work instead of saving it, so they are removed from the rotation.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Tuple

ONE_LINER = "one_liner"
TWO_LINER = "two_liner"
STANDARD = "standard"
FULLER_INTRO = "fuller_intro"

LENGTH_SLOTS: Tuple[str, ...] = (ONE_LINER, TWO_LINER, STANDARD, FULLER_INTRO)

SLOT_LABELS: Dict[str, str] = {
    ONE_LINER: "One-liner",
    TWO_LINER: "Two-liner",
    STANDARD: "Standard",
    FULLER_INTRO: "Fuller intro",
}

# production values
SHAPE_RULES: Dict[str, dict] = {
    ONE_LINER: {"paras": (1, 1), "sentences": (1, 1), "max_words_per_para": 45},
    TWO_LINER: {"paras": (2, 2), "sentences": (2, 2), "max_words_per_para": 45},
    STANDARD: {"paras": (3, 3), "sentences": (3, 5), "max_words_per_para": 60},
    FULLER_INTRO: {"paras": (4, 4), "sentences": (4, 8), "max_words_per_para": 70},
}

SLOT_GUIDANCE: Dict[str, str] = {
    ONE_LINER: "One paragraph, one sentence. Anchor plus ask.",
    TWO_LINER: "Two paragraphs, one sentence each: the shared history, then the ask.",
    STANDARD: "Three paragraphs: anchor, what changed, a soft ask.",
    FULLER_INTRO: "Four paragraphs: re-introduce, shared history, recent work, ask.",
}

_GREETING = re.compile(r"^(hi|hey|hello|dear)\b[^\n]{0,40}[,!:\-]\s*$", re.IGNORECASE)
_SIGNOFF = re.compile(
    r"^(best|thanks|thank you|cheers|talk soon|warmly|regards|all the best|speak soon)\b",
    re.IGNORECASE,
)
_NAME_TOKEN = re.compile(r"^[A-Z][A-Za-z'.\-]*$")
_INLINE_SIGNOFF = re.compile(
    r"\s+(?:talk soon|best|thanks|cheers|speak soon)[!,.]?\s*-?\s*[A-Z][A-Za-z]*\s*$",
    re.IGNORECASE,
)


def _is_bare_name_line(line: str) -> bool:
    line = re.sub(r"^[-\s]+|[,!\-\s]+$", "", line.strip())
    tokens = line.split()
    return 1 <= len(tokens) <= 3 and all(_NAME_TOKEN.match(t) for t in tokens)


def body_paragraphs(draft: str) -> List[str]:
    """Paragraphs of the body, with greeting and sign-off block removed.

    Line endings are normalised first. Splitting raw CRLF text on ``"\\n\\n"`` finds no
    paragraph break, which silently turns a whole email into one paragraph.
    """
    text = (draft or "").replace("\r\n", "\n").replace("\r", "\n")
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    body: List[str] = []
    for i, para in enumerate(paras):
        if i == 0 and (_GREETING.match(para) or _is_bare_name_line(para)):
            continue
        if _SIGNOFF.match(para):
            break
        body.append(para)
    if len(body) > 1 and body[-1] == paras[-1] and _is_bare_name_line(body[-1]):
        body.pop()
    if body:
        body[-1] = _INLINE_SIGNOFF.sub("", body[-1]).strip() or body[-1]
    return body


def count_sentences(text: str) -> int:
    """Count sentence terminators, ignoring decimals and a few common abbreviations."""
    t = re.sub(r"\b(mr|mrs|ms|dr|vs|etc|inc|e\.g|i\.e)\.", r"\1", text or "", flags=re.I)
    t = re.sub(r"(\d)\.(\d)", r"\1\2", t)
    return len([s for s in re.split(r"[.!?]+(?:\s|$)", t) if s.strip()])


def body_word_total(draft: str) -> int:
    """Total words across body paragraphs."""
    return sum(len(p.split()) for p in body_paragraphs(draft))


def check_shape(draft: str, slot: str, max_total_words: int = 0) -> List[str]:
    """Return human-readable violations; an empty list means the draft fits ``slot``.

    An unknown slot or an empty draft returns ``[]``: an unrecognised input must never block
    a send on its own.
    """
    rule = SHAPE_RULES.get(slot)
    paras = body_paragraphs(draft)
    if not rule or not paras:
        return []
    problems: List[str] = []
    if max_total_words:
        total = sum(len(p.split()) for p in paras)
        if total > max_total_words:
            problems.append(
                f"{total} words in the body (sender ceiling {max_total_words}); cut words, "
                "do not just re-split paragraphs"
            )
    lo, hi = rule["paras"]
    if not lo <= len(paras) <= hi:
        want = str(lo) if lo == hi else f"{lo}-{hi}"
        problems.append(f"{len(paras)} body paragraph(s), slot wants {want}")
    slo, shi = rule["sentences"]
    sentences = sum(count_sentences(p) for p in paras)
    if not slo <= sentences <= shi:
        want = str(slo) if slo == shi else f"{slo}-{shi}"
        problems.append(f"{sentences} sentence(s), slot wants {want}")
    cap = rule["max_words_per_para"]
    for i, para in enumerate(paras, start=1):
        words = len(para.split())
        if words > cap:
            problems.append(f"paragraph {i} is {words} words (max {cap})")
    return problems


def slot_of_draft(draft: str) -> str:
    """The slot a draft actually reads as, measured from its text.

    The label shown next to a draft must describe the draft, not the slot it was asked for.
    Returns ``""`` for an empty draft.
    """
    paras = body_paragraphs(draft)
    if not paras:
        return ""
    for slot in LENGTH_SLOTS:
        if not check_shape(draft, slot):
            return slot
    return LENGTH_SLOTS[min(len(paras), len(LENGTH_SLOTS)) - 1]


def restrict_slot(slot: str, rotation: int, allowed: Optional[Sequence[str]] = None) -> str:
    """Clamp ``slot`` into a sender's allowed set while still rotating.

    A disallowed slot is replaced by ``allowed[rotation % len(allowed)]`` rather than one fixed
    replacement, so a restricted sender still alternates between the slots they do write.
    """
    if not allowed or slot in allowed:
        return slot
    return list(allowed)[rotation % len(allowed)]


def assign_slots(
    count: int, rotation: int, allowed: Optional[Sequence[str]] = None
) -> List[str]:
    """Assign one slot per draft in a batch, rotating so the batch varies in length.

    With ``allowed`` set, the batch cycles through the allowed slots only (still in short to
    long order), so a restricted sender keeps varied lengths.
    ``rotation`` is a stable offset (for example the day number), so a preview and the real
    send of the same batch get the same slots.
    """
    cycle = [s for s in LENGTH_SLOTS if not allowed or s in allowed] or list(LENGTH_SLOTS)
    return [cycle[(rotation + i) % len(cycle)] for i in range(max(0, count))]
