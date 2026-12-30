import pytest
from mcp import Client

from site_handover.server import mcp


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client():
    async with Client(mcp, raise_exceptions=True) as connected:
        yield connected


@pytest.mark.anyio
async def test_lists_expected_tools(client: Client) -> None:
    tools = await client.list_tools()
    names = {tool.name for tool in tools.tools}
    assert names == {
        "list_sites",
        "search_sites",
        "get_site",
        "get_handover_checklist",
        "list_required_ports",
        "add_site_note",
    }


@pytest.mark.anyio
async def test_get_site_returns_marais_record(client: Client) -> None:
    result = await client.call_tool("get_site", {"site_id": "northline-marais"})
    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["client"] == "Northline Retail"
    assert result.structured_content["fictional"] is True


@pytest.mark.anyio
async def test_unknown_site_is_a_tool_error(client: Client) -> None:
    result = await client.call_tool("get_site", {"site_id": "missing-site"})
    assert result.is_error is True
    assert "Unknown site" in result.content[0].text


@pytest.mark.anyio
async def test_site_resource_renders_markdown(client: Client) -> None:
    result = await client.read_resource("site://atelier-lumiere-lyon")
    assert "Atelier Lumiere" in result.contents[0].text
    assert "Omada" in result.contents[0].text or "omada" in result.contents[0].text
