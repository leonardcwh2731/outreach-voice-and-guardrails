"""Extract a JSON value from a model reply that may contain prose around it.

The tempting one-liner, ``re.search(r"\\{.*\\}", reply, re.DOTALL)``, is greedy: it spans
from the first ``{`` to the last ``}``. When a model answers, second-guesses itself in prose,
and answers again, that span covers two objects plus the prose between them and fails to
parse. The caller then sees "no answer" and silently drops the data.

Rules applied here:

1. The last complete top-level value wins. A model's correction comes after its draft.
2. Candidates are confirmed by ``json.JSONDecoder.raw_decode``, not by counting braces, so a
   brace inside a string cannot fool the scan.
3. After a value decodes, scanning resumes after its end. Scanning inside it would collect
   nested objects, and "the last object" would become the last nested leaf.

Both functions never raise; they return ``None`` when nothing decodes.
"""

from __future__ import annotations

import json
import re
from typing import Any, List, Optional, Union

_FENCE = re.compile(r"^```(?:json)?\s*$|^```\s*$", re.MULTILINE)

JsonValue = Union[dict, list]


def extract_json(reply: str, *, prefer: str = "last") -> Optional[JsonValue]:
    """Return the JSON object or array embedded in ``reply``.

    Args:
        reply: raw model output.
        prefer: ``"last"`` (default) returns the final complete value; ``"first"`` the earliest.

    Returns:
        The decoded dict or list, or ``None`` if no value decodes.
    """
    if not isinstance(reply, str) or not reply.strip():
        return None
    text = _FENCE.sub("", reply)
    decoder = json.JSONDecoder()
    found: List[Any] = []
    i, n = 0, len(text)
    while i < n:
        if text[i] not in "{[":
            i += 1
            continue
        try:
            value, end = decoder.raw_decode(text, i)
        except ValueError:
            i += 1
            continue
        if isinstance(value, (dict, list)):
            if prefer == "first":
                return value
            found.append(value)
        i = max(end, i + 1)
    return found[-1] if found else None


def extract_json_dict(reply: str, *, prefer: str = "last") -> Optional[dict]:
    """Like :func:`extract_json` but only accepts an object (callers index into keys)."""
    value = extract_json(reply, prefer=prefer)
    return value if isinstance(value, dict) else None
