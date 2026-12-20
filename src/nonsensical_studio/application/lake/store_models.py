"""Copy a model snapshot from the local Hugging Face cache into the lake bucket (models/...), file by file,
skipping files already stored with the same sha256, and record them in the lake table `models`."""

import hashlib
import time
from pathlib import Path
from typing import Any

from nonsensical_studio.domain.lake.model_store import licence_ok, missing, model_key
from nonsensical_studio.ports.lake.lake import Lake


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 24), b""):
            h.update(chunk)
    return h.hexdigest()


def store_model(lake: Lake, repo_id: str, revision: str, snapshot: Path, licence: str) -> list[str]:
    if not licence_ok(licence):
        raise SystemExit(f"{repo_id}: licence {licence!r} is not on the commercial-safe list; not stored")
    files = {p.relative_to(snapshot).as_posix(): p for p in sorted(snapshot.rglob("*")) if p.is_file()}
    sums = {rel: sha256(p.resolve()) for rel, p in files.items()}
    todo = missing(lake.read("models"), repo_id, revision, sums)
    rows: list[dict[str, Any]] = []
    for rel in todo:
        local = files[rel].resolve()  # HF snapshots are symlinks into blobs/
        lake.put_file(local, model_key(repo_id, revision, rel))
        rows.append({"repo_id": repo_id, "revision": revision, "path": rel, "sha256": sums[rel],
                     "bytes": local.stat().st_size, "licence": licence,
                     "stored_at": time.strftime("%Y-%m-%dT%H:%M:%S")})  # fmt: skip
    lake.append("models", rows)
    return [f"stored {r['path']} ({r['bytes'] / 1e6:.0f} MB)" for r in rows] or ["already stored, nothing to do"]
