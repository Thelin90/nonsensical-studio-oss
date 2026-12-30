"""Fixtures shared by every test. Data that only one test file needs stays in that file."""

from typing import Any

import pytest
import yaml

from nonsensical_studio.config import ROOT
from nonsensical_studio.models.script.script import Script
from nonsensical_studio.models.script.word import Word
from tests.fakes import Calls, words_from


@pytest.fixture
def narration() -> str:
    """Three sentences, so three shots."""
    return "So the town sent boats. The geese scattered fast. The geese won."


@pytest.fixture
def words(narration: str) -> list[Word]:
    """The narration as spoken, one word every half second."""
    return words_from(narration)


@pytest.fixture
def script(narration: str) -> Script:
    """The narration with one picture prompt per sentence and a hook title."""
    return Script(narration, ["town", "geese scatter", "geese win"], ["TOWN VS", "GEESE?"])


@pytest.fixture
def calls() -> Calls:
    """The log the fake adapters write to, in call order."""
    return Calls()


@pytest.fixture
def lessons() -> list[dict[str, Any]]:
    """The real lessons file, so a broken lesson fails the tests."""
    loaded: list[dict[str, Any]] = yaml.safe_load((ROOT / "knowledge" / "lessons.yaml").read_text())
    return loaded


@pytest.fixture(autouse=True)
def quiet_machine(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never read or wait on the Mac's real memory: every heavy model fits at once."""
    from nonsensical_studio.adapters.project import memory

    monkeypatch.setattr(memory, "total_gb", lambda: 24.0)
    monkeypatch.setattr(memory, "free_gb", lambda: 24.0)
    monkeypatch.setattr(memory, "swapped_out_gb", lambda: 0.0)
