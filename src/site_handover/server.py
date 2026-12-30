from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from site_handover.models import (
    ChecklistResult,
    Controller,
    NoteResult,
    PortList,
    SiteList,
    SiteRecord,
    SiteStatus,
)
from site_handover.store import SiteStore

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False, idempotent_hint=True)
WRITE = ToolAnnotations(
    read_only_hint=False,
    destructive_hint=False,
    idempotent_hint=False,
    open_world_hint=False,
)

store = SiteStore()

mcp = MCPServer(
    "Client Site Handover",
    title="AI MCP Client Site Handover",
    description="Look up fictional client network sites, checklists, VLANs, and controller ports.",
    version="0.1.0",
    instructions=(
        "All site records are fictional training data. "
        "Call search_sites or list_sites before get_site. "
        "Use get_handover_checklist before writing a client handover. "
        "Use list_required_ports for the controller reference. "
        "Call add_site_note only when the user asks to record a note."
    ),
)


def _site_or_tool_error(site_id: str) -> SiteRecord:
    try:
        return store.get_site(site_id)
    except KeyError as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(title="List sites", annotations=READ_ONLY)
def list_sites(
    status: Annotated[
        SiteStatus | None,
        Field(description="Optional status filter: ready, attention, or blocked."),
    ] = None,
) -> SiteList:
    """List fictional client sites, optionally filtered by handover status."""
    return store.list_sites(status)


@mcp.tool(title="Search sites", annotations=READ_ONLY)
def search_sites(
    query: Annotated[str, Field(description="Client, site, city, controller, or issue text.")],
) -> SiteList:
    """Search fictional client sites by name, city, controller, or open issue."""
    return store.search_sites(query)


@mcp.tool(title="Get site", annotations=READ_ONLY)
def get_site(
    site_id: Annotated[str, Field(description="Site id, for example northline-marais.")],
) -> SiteRecord:
    """Return one fictional site record, including VLANs, devices, issues, and notes."""
    return _site_or_tool_error(site_id)


@mcp.tool(title="Get handover checklist", annotations=READ_ONLY)
def get_handover_checklist(
    site_id: Annotated[str, Field(description="Site id, for example harbor-clinic-nantes.")],
) -> ChecklistResult:
    """Return the handover checklist for one fictional site."""
    try:
        return store.get_checklist(site_id)
    except KeyError as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(title="List required ports", annotations=READ_ONLY)
def list_required_ports(
    controller: Annotated[
        Controller,
        Field(description="Controller family: unifi, omada, or fortigate."),
    ],
) -> PortList:
    """Return the lab port reference for one controller family."""
    return store.list_ports(controller)


@mcp.tool(title="Add site note", annotations=WRITE)
def add_site_note(
    site_id: Annotated[str, Field(description="Site id to attach the note to.")],
    text: Annotated[str, Field(description="Note text to record for the handover.", min_length=1)],
    author: Annotated[str, Field(description="Name to store with the note.")] = "field-engineer",
) -> NoteResult:
    """Record a note on a fictional site. Use only when the user asks to save a note."""
    try:
        note = store.add_note(site_id, text, author)
        site = store.get_site(site_id)
    except KeyError as exc:
        raise ToolError(str(exc)) from exc
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    return NoteResult(site_id=site.id, note=note, note_count=len(site.notes))


@mcp.resource("sites://index", mime_type="application/json", title="Site index")
def site_index() -> dict[str, list[dict[str, str | int]]]:
    """Index of every fictional site."""
    listing = store.list_sites()
    return {"sites": [site.model_dump() for site in listing.sites]}


@mcp.resource("site://{site_id}", mime_type="text/markdown", title="Site handover")
def site_resource(site_id: str) -> str:
    """Markdown handover for one fictional site."""
    try:
        return store.render_site(site_id)
    except KeyError as exc:
        raise ResourceNotFoundError(str(exc)) from exc


@mcp.prompt(title="Handover brief")
def handover_brief(
    site_id: Annotated[str, Field(description="Site id to brief.")],
) -> str:
    """Draft a client handover brief from one fictional site record."""
    try:
        record = store.render_site(site_id)
    except KeyError as exc:
        raise ToolError(str(exc)) from exc
    return (
        "Write a concise client handover brief from this fictional site record. "
        "Include status, topology, VLANs, open issues, and remaining checklist items. "
        "Do not invent devices or passwords.\n\n"
        f"{record}"
    )


@mcp.prompt(title="Visit checklist")
def visit_checklist(
    site_id: Annotated[str, Field(description="Site id for the visit.")],
    focus: Annotated[
        Literal["handover", "wifi", "firewall"],
        Field(description="What the visit should focus on."),
    ] = "handover",
) -> str:
    """Prepare a short on-site checklist for one fictional site."""
    try:
        record = store.render_site(site_id)
    except KeyError as exc:
        raise ToolError(str(exc)) from exc
    return (
        f"Prepare a short on-site {focus} checklist from this fictional record. "
        "Keep only actions that can be done during one visit.\n\n"
        f"{record}"
    )


def main() -> None:
    mcp.run()
