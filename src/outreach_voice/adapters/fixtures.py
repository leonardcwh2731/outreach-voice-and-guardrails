"""Mock sent-mail source: reads the synthetic fixture in ``data/sample/sent_mail.json``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List


class FixtureSentMail:
    """Same interface as ``GmailSentMail``; no network, no credentials."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def sent_messages(self, limit: int = 500) -> List[dict]:
        """Up to ``limit`` sends from the fixture file."""
        return json.loads(self.path.read_text())["sends"][:limit]
