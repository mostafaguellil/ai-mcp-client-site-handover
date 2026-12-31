import json
import os
import threading
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path

from site_handover.models import (
    ChecklistResult,
    Controller,
    PortList,
    PortRequirement,
    SiteList,
    SiteNote,
    SiteRecord,
    SiteStatus,
    SiteSummary,
)

PORT_REFERENCE: dict[Controller, list[PortRequirement]] = {
    "unifi": [
        PortRequirement(port="11443", protocol="TCP", purpose="UniFi OS Server web console"),
        PortRequirement(port="8080", protocol="TCP", purpose="Device inform"),
        PortRequirement(port="3478", protocol="UDP", purpose="STUN"),
        PortRequirement(port="443", protocol="TCP", purpose="Controller HTTPS when the site uses the standard console port"),
    ],
    "omada": [
        PortRequirement(port="8043", protocol="TCP", purpose="Omada Controller HTTPS dashboard"),
        PortRequirement(port="8088", protocol="TCP", purpose="Omada Controller HTTP portal"),
        PortRequirement(port="29814", protocol="TCP", purpose="Controller discovery"),
        PortRequirement(port="29811-29816", protocol="TCP", purpose="Device adoption and management"),
    ],
    "fortigate": [
        PortRequirement(port="443", protocol="TCP", purpose="FortiGate HTTPS administration"),
        PortRequirement(port="541", protocol="TCP", purpose="FortiGuard updates, if the site uses them"),
        PortRequirement(port="4500", protocol="UDP", purpose="IPsec NAT traversal, if a VPN is in scope"),
    ],
}


class SiteStore:
    def __init__(self, notes_path: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._notes_path = notes_path or _default_notes_path()
        self._sites = self._load_sites()

    def list_sites(self, status: SiteStatus | None = None) -> SiteList:
        summaries = [self._summary(site) for site in self._sites]
        if status is not None:
            summaries = [site for site in summaries if site.status == status]
        return SiteList(sites=summaries)

    def search_sites(self, query: str) -> SiteList:
        needle = query.strip().lower()
        if not needle:
            return self.list_sites()
        matches = []
        for site in self._sites:
            haystack = " ".join(
                [
                    site.id,
                    site.client,
                    site.site_name,
                    site.city,
                    site.controller,
                    site.status,
                    site.summary,
                    " ".join(site.open_issues),
                ]
            ).lower()
            if needle in haystack:
                matches.append(self._summary(site))
        return SiteList(sites=matches)

    def get_site(self, site_id: str) -> SiteRecord:
        site = self._find(site_id)
        return site.model_copy(update={"notes": self._notes_for(site.id)})

    def get_checklist(self, site_id: str) -> ChecklistResult:
        site = self.get_site(site_id)
        remaining = sum(1 for item in site.checklist if not item.done)
        return ChecklistResult(
            site_id=site.id,
            client=site.client,
            site_name=site.site_name,
            status=site.status,
            remaining=remaining,
            items=site.checklist,
        )

    def list_ports(self, controller: Controller) -> PortList:
        return PortList(controller=controller, ports=PORT_REFERENCE[controller])

    def add_note(self, site_id: str, text: str, author: str = "field-engineer") -> SiteNote:
        site = self._find(site_id)
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Note text cannot be empty.")
        note = SiteNote(
            created_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            author=author.strip() or "field-engineer",
            text=cleaned,
        )
        with self._lock:
            notes = self._read_notes()
            notes.setdefault(site.id, []).append(note.model_dump())
            self._write_notes(notes)
        return note

    def render_site(self, site_id: str) -> str:
        site = self.get_site(site_id)
        lines = [
            f"{site.client} — {site.site_name} ({site.city})",
            f"Status: {site.status}",
            f"Controller: {site.controller}",
            site.summary,
            "",
            "Topology:",
            site.topology,
            "",
            "VLANs:",
        ]
        for vlan in site.vlans:
            lines.append(f"- {vlan.id} {vlan.name}: {vlan.subnet} ({vlan.purpose})")
        lines.append("")
        lines.append("Open issues:")
        if site.open_issues:
            lines.extend(f"- {issue}" for issue in site.open_issues)
        else:
            lines.append("- None")
        lines.append("")
        lines.append("Checklist:")
        for item in site.checklist:
            mark = "done" if item.done else "open"
            lines.append(f"- [{mark}] {item.item} ({item.owner})")
        if site.notes:
            lines.append("")
            lines.append("Notes:")
            lines.extend(f"- {note.created_at} {note.author}: {note.text}" for note in site.notes)
        return "\n".join(lines)

    def _summary(self, site: SiteRecord) -> SiteSummary:
        return SiteSummary(
            id=site.id,
            client=site.client,
            site_name=site.site_name,
            city=site.city,
            controller=site.controller,
            status=site.status,
            open_issue_count=len(site.open_issues),
        )

    def _find(self, site_id: str) -> SiteRecord:
        wanted = site_id.strip().lower()
        for site in self._sites:
            if site.id == wanted:
                return site
        known = ", ".join(site.id for site in self._sites)
        raise KeyError(f"Unknown site {site_id!r}. Known sites: {known}.")

    def _notes_for(self, site_id: str) -> list[SiteNote]:
        raw_notes = self._read_notes().get(site_id, [])
        return [SiteNote.model_validate(note) for note in raw_notes]

    def _load_sites(self) -> list[SiteRecord]:
        override = os.environ.get("SITE_HANDOVER_DATA")
        if override:
            payload = json.loads(Path(override).read_text(encoding="utf-8"))
        else:
            payload = json.loads(files("site_handover").joinpath("data/sites.json").read_text(encoding="utf-8"))
        return [SiteRecord.model_validate(site) for site in payload["sites"]]

    def _read_notes(self) -> dict[str, list[dict[str, str]]]:
        if not self._notes_path.exists():
            return {}
        return json.loads(self._notes_path.read_text(encoding="utf-8"))

    def _write_notes(self, notes: dict[str, list[dict[str, str]]]) -> None:
        self._notes_path.parent.mkdir(parents=True, exist_ok=True)
        self._notes_path.write_text(json.dumps(notes, indent=2) + "\n", encoding="utf-8")


def _default_notes_path() -> Path:
    override = os.environ.get("SITE_HANDOVER_NOTES")
    if override:
        return Path(override)
    return Path.cwd() / "var" / "notes.json"
