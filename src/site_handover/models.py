from typing import Literal

from pydantic import BaseModel, Field

SiteStatus = Literal["ready", "attention", "blocked"]
Controller = Literal["unifi", "omada", "fortigate"]


class Vlan(BaseModel):
    id: int
    name: str
    subnet: str
    purpose: str


class Ssid(BaseModel):
    name: str
    vlan_id: int
    security: str
    notes: str = ""


class Device(BaseModel):
    name: str
    role: str
    model: str
    management_ip: str


class PortRequirement(BaseModel):
    port: str
    protocol: str
    purpose: str


class ChecklistItem(BaseModel):
    item: str
    done: bool
    owner: str


class SiteNote(BaseModel):
    created_at: str
    author: str
    text: str


class SiteSummary(BaseModel):
    id: str
    client: str
    site_name: str
    city: str
    controller: Controller
    status: SiteStatus
    open_issue_count: int


class SiteList(BaseModel):
    sites: list[SiteSummary]


class SiteRecord(BaseModel):
    id: str
    client: str
    site_name: str
    city: str
    address: str
    controller: Controller
    status: SiteStatus
    summary: str
    topology: str
    vlans: list[Vlan]
    ssids: list[Ssid]
    devices: list[Device]
    open_issues: list[str]
    checklist: list[ChecklistItem]
    notes: list[SiteNote] = Field(default_factory=list)
    fictional: bool = True


class ChecklistResult(BaseModel):
    site_id: str
    client: str
    site_name: str
    status: SiteStatus
    remaining: int
    items: list[ChecklistItem]


class PortList(BaseModel):
    controller: Controller
    reference_only: bool = True
    ports: list[PortRequirement]


class NoteResult(BaseModel):
    site_id: str
    note: SiteNote
    note_count: int
