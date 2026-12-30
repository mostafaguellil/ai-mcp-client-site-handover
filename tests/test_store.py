from pathlib import Path

import pytest

from site_handover.store import SiteStore


@pytest.fixture
def store(tmp_path: Path) -> SiteStore:
    return SiteStore(notes_path=tmp_path / "notes.json")


def test_lists_three_fictional_sites(store: SiteStore) -> None:
    listing = store.list_sites()
    assert [site.id for site in listing.sites] == [
        "northline-marais",
        "atelier-lumiere-lyon",
        "harbor-clinic-nantes",
    ]


def test_filters_blocked_sites(store: SiteStore) -> None:
    listing = store.list_sites("blocked")
    assert [site.id for site in listing.sites] == ["harbor-clinic-nantes"]


def test_search_finds_guest_wifi_issue(store: SiteStore) -> None:
    listing = store.search_sites("guest wi-fi")
    assert [site.id for site in listing.sites] == ["northline-marais"]


def test_unknown_site_raises(store: SiteStore) -> None:
    with pytest.raises(KeyError, match="Unknown site"):
        store.get_site("missing-site")


def test_add_note_persists(store: SiteStore) -> None:
    note = store.add_note("northline-marais", "Checked the guest SSID after 18:00.")
    site = store.get_site("northline-marais")
    assert note.text == "Checked the guest SSID after 18:00."
    assert site.notes[-1].text == note.text
