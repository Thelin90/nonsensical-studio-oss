"""Every dependency is pinned to one exact version: updates come through Dependabot PRs, never silently."""

import re
import tomllib
from pathlib import Path

PYPROJECT = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())


def test_every_dependency_is_pinned_exactly() -> None:
    project = PYPROJECT["project"]
    deps = project["dependencies"] + [d for group in project["optional-dependencies"].values() for d in group]
    loose = [d for d in deps if not re.search(r"==[0-9]", d.split(";")[0])]
    assert not loose, f"pin these with ==: {loose}"
