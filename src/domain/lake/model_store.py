"""Model weights in our own object storage (owner, 2026-12-13): every model we run is kept in the lake's S3
bucket under models/<repo id>/<revision>/, with its licence and a sha256 per file, so a run is reproducible and
a new machine pulls weights from us, not from the internet.

Only on the local VersityGW server: weights are tens of GB and would break the R2 free tier (domain/lake/budget.py)."""

from typing import Any

# Licences we may use commercially (CLAUDE.md). A model without one of these is refused.
ALLOWED_LICENCES = ("apache-2.0", "mit", "bsd-3-clause", "openrail", "creativeml-openrail-m")


def model_key(repo_id: str, revision: str, relpath: str) -> str:
    return f"models/{repo_id}/{revision}/{relpath}"


def licence_ok(licence: str) -> bool:
    return licence.strip().lower() in ALLOWED_LICENCES


def missing(rows: list[dict[str, Any]], repo_id: str, revision: str, files: dict[str, str]) -> list[str]:
    """Files (relpath -> sha256) not yet stored for this model revision with the same checksum."""
    stored = {(r["repo_id"], r["revision"], r["path"]): r["sha256"] for r in rows}
    return [p for p, sha in sorted(files.items()) if stored.get((repo_id, revision, p)) != sha]
