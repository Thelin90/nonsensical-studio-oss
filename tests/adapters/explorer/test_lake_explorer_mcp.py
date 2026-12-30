import asyncio
from typing import Any

import pytest
from fastmcp import Client

from nonsensical_studio.adapters.explorer.lake_explorer_api import create_app


class Lake:
    def catalog(self) -> list[dict[str, Any]]:
        return [{"schema": "feature_store", "table": "feat_media", "columns": ["media_id"]}]

    def query(self, sql: str) -> dict[str, Any]:
        if not sql.lstrip().upper().startswith("SELECT"):
            raise ValueError("read-only explorer")
        return {"columns": ["n"], "rows": [[1]], "ms": 1}


def tools(*calls: tuple[str, dict[str, Any]]) -> tuple[set[str], list[Any]]:
    async def go() -> tuple[set[str], list[Any]]:
        async with Client(create_app(Lake()).state.mcp) as client:  # type: ignore[arg-type]
            names = {t.name for t in await client.list_tools()}
            return names, [(await client.call_tool(n, a)).data for n, a in calls]

    return asyncio.run(go())


def test_agents_get_the_read_only_routes_as_tools():
    names, (catalog, result) = tools(("catalog", {}), ("lake_query", {"sql": "SELECT 1 AS n"}))
    assert {"catalog", "lake_query", "saved", "list_shorts", "shorts", "trajectory", "inference"} == names
    assert catalog[0]["table"] == "feat_media" and result["rows"] == [[1]]


def test_writes_stay_with_the_owner():
    names, _ = tools()
    assert not names & {"add_note", "choose_short", "submit_render", "submit_lake", "submit_query", "refresh"}
    with pytest.raises(Exception, match="read-only"):
        tools(("lake_query", {"sql": "DELETE FROM feature_store.feat_media"}))
