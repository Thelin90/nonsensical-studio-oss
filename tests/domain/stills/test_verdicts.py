from nonsensical_studio.domain.stills.verdicts import passes
from nonsensical_studio.models.animation.verdict import Verdict


def test_a_question_line_passes_on_a_caption_mismatch_alone() -> None:
    mismatch = Verdict(False, ["caption_mismatch"], "[3] caption_mismatch: shows no answer")
    assert passes(mismatch, "How does a dog outrank his owner?")
    assert not passes(mismatch, "He outranked his owner.")
    assert not passes(Verdict(False, ["caption_mismatch", "wrong_subject"], ""), "Why?")
