import re
from pathlib import Path

CHANGELOG = Path(__file__).parents[1] / "CHANGELOG.md"


def entries() -> dict[str, str]:
    parts = re.split(r"^## (v\d+\.\d+\.\d+)\s*$", CHANGELOG.read_text(), flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def test_every_release_is_at_most_50_words():
    found = entries()
    assert found, "no releases in CHANGELOG.md"
    for tag, text in found.items():
        assert len(text.split()) <= 50, f"{tag} has {len(text.split())} words (max 50)"


def test_package_version_has_an_entry():
    version = re.search(r'^version = "(.+)"', (CHANGELOG.parent / "pyproject.toml").read_text(), re.M)
    assert version and f"v{version.group(1)}" in entries()
