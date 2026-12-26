from nonsensical_studio.domain.stills.verdicts import passes
from nonsensical_studio.models.animation.verdict import Verdict


def test_a_question_line_passes_on_a_caption_mismatch_alone() -> None:
    mismatch = Verdict(False, ["caption_mismatch"], "[3] caption_mismatch: shows no answer")
    assert passes(mismatch, "How does a dog outrank his owner?")
    assert not passes(mismatch, "He outranked his owner.")
    assert not passes(Verdict(False, ["caption_mismatch", "wrong_subject"], ""), "Why?")


def test_with_trait_questions_the_traits_decide_the_subject() -> None:
    wrong = Verdict(False, ["wrong_subject"], "[3] wrong_subject: another breed")
    assert passes(wrong, "He saluted.", traits=True) and not passes(wrong, "He saluted.")
    assert not passes(Verdict(False, ["wrong_subject", "period_wrong"], ""), "He saluted.", traits=True)
