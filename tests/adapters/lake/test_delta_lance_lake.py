from pathlib import Path

from nonsensical_studio.adapters.lake.delta_lance_lake import DeltaLanceLake


def test_lake_keeps_columns_missing_from_the_first_row(tmp_path: Path) -> None:
    lake = DeltaLanceLake(str(tmp_path))
    lake.write("t", [{"id": "still"}, {"id": "take", "seed": 2}])
    assert {r["id"]: r.get("seed") for r in lake.read("t")} == {"still": None, "take": 2}
