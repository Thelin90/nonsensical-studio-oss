import pytest

from nonsensical_studio.domain.project.contract import ContractError, checked_one
from nonsensical_studio.models.stills.contracts import IdentityLine, SubjectTraits


def test_subject_traits() -> None:
    traits = {"must": ["a short tail"], "never": ["a long tail"], "avoid_in_motion": ["turning around"]}
    assert checked_one(traits, SubjectTraits, "subject.yaml") == traits
    assert checked_one({"must": ["a short tail"]}, SubjectTraits, "subject.yaml")
    with pytest.raises(ContractError, match="subject.yaml row 1 field must"):
        checked_one({"must": "a short tail"}, SubjectTraits, "subject.yaml")


def test_identity_line() -> None:
    line = {"identity": {"shots/01.png": 0.81, "shots/02.png": None}}
    assert checked_one(line, IdentityLine, "still_identity_worker.py") == line
    with pytest.raises(ContractError, match="field identity"):
        checked_one({"identity": [0.8]}, IdentityLine, "still_identity_worker.py")
