"""Read and write JSON, JSON lines and YAML files through their data contracts (domain/project/contract.py).

Pandera loads on first use, so the CLI stays quick to start."""

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

if TYPE_CHECKING:
    import pandera.polars as pa

Row = dict[str, Any]


def read_jsonl(path: Path, model: "type[pa.DataFrameModel]") -> list[Row]:
    """Every line of a JSON lines file, checked; [] without the file."""
    from nonsensical_studio.domain.project.contract import ContractError, checked

    if not path.exists():
        return []
    rows = []
    for i, line in enumerate(path.read_text().splitlines(), start=1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ContractError(f"{path} line {i}: not JSON ({e.msg})") from None
    return checked(rows, model, str(path))


def append_jsonl(path: Path, rows: list[Row], model: "type[pa.DataFrameModel]") -> None:
    """Append rows to a JSON lines file once they all meet the contract."""
    from nonsensical_studio.domain.project.contract import checked

    checked(rows, model, str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)


def read_yaml_rows(path: Path, model: "type[pa.DataFrameModel]") -> list[Row]:
    """A YAML file holding a list of objects (knowledge/lessons.yaml), checked."""
    from nonsensical_studio.domain.project.contract import ContractError, checked

    rows: Any = yaml.safe_load(path.read_text()) or []
    if not isinstance(rows, list):
        raise ContractError(f"{path}: expected a list")
    return checked(rows, model, str(path))


def read_era(path: Path) -> dict[str, Any]:
    """era.json with every section's entries checked (models/research/contracts.py)."""
    from nonsensical_studio.domain.project.contract import ContractError, checked
    from nonsensical_studio.models.research.contracts import SECTIONS

    era = json.loads(path.read_text())
    if not isinstance(era, dict):
        raise ContractError(f"{path}: expected an object")
    for section, model in SECTIONS.items():
        entries = era.get(section) or []
        if not isinstance(entries, list):
            raise ContractError(f"{path} field {section}: expected a list")
        checked(entries, model, f"{path} {section}")
    return era


def read_subject(path: Path) -> dict[str, Any]:
    """refs/subject.yaml checked; {} without the file."""
    from nonsensical_studio.domain.project.contract import checked_one
    from nonsensical_studio.models.stills.contracts import SubjectTraits

    if not path.exists():
        return {}
    traits: Any = yaml.safe_load(path.read_text()) or {}
    return checked_one(traits, SubjectTraits, str(path))
