from __future__ import annotations

import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent.parent / "data" / "sample"


@pytest.fixture(scope="session")
def sample_mail() -> dict:
    return json.loads((DATA / "sent_mail.json").read_text())


@pytest.fixture(scope="session")
def sample_contacts() -> list:
    return json.loads((DATA / "contacts.json").read_text())
