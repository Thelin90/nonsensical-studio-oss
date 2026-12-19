"""Compare spoken words with script words."""

import re


def norm(s: str) -> str:
    """Lowercase alphanumerics only, for matching spoken words to script words."""
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _norm(text: str) -> list[str]:
    import re

    return [w for w in re.sub(r"[^a-z0-9' ]", " ", text.lower()).split() if w]


def misheard(script: str, heard: str) -> list[str]:
    """Script words the transcript does not contain in order: words the voice slurred or the listener would miss.
    Stubby v3 (2026-12-13): the owner clone's 'shrapnel' came back as 'trapknell', 'outranking' as 'up ranking'."""
    from difflib import SequenceMatcher

    want, got = _norm(script), _norm(heard)
    matched: set[int] = set()
    for block in SequenceMatcher(None, want, got, autojunk=False).get_matching_blocks():
        matched.update(range(block.a, block.a + block.size))
    return [w for i, w in enumerate(want) if i not in matched]
