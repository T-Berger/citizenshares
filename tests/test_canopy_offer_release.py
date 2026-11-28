import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from citizienshares.map_server import MAP_ASSETS, PACKAGE
from citizienshares.offer_repository import OfferRepository, Record

PROJECT_ID = "resident-9ea8dcf44f1842f6bf01105c0f628f4b"
OWNER = "DemoMaraWillow"
TITLE = "Lindenmarkt Solar Canopy"
OLD_TITLE = TITLE + " (demo)"


def open_catalog(database: Path) -> OfferRepository:
    return OfferRepository(database, MAP_ASSETS / "projects.json", PACKAGE / "offers")


def resident_proposal(
    repository: OfferRepository,
    monkeypatch: pytest.MonkeyPatch,
    project_id: str = PROJECT_ID,
    owner: str = OWNER,
    name: str = OLD_TITLE,
) -> Record:
    project_uuid = UUID(project_id.removeprefix("resident-"))
    monkeypatch.setattr("citizienshares.offer_repository.uuid4", lambda: project_uuid)
    return repository.publish_project(
        owner,
        {
            "request_id": str(uuid4()),
            "name": name,
            "category": "energy",
            "village": "Lindenmarkt",
            "purpose": "Provide shade and power at the market.",
            "operations": "Maintain a solar canopy over the market stalls.",
            "benefit": "Keep the shared market fridge cool.",
            "milestones": ["Compare the weekday and weekend meter readings."],
            "latitude": 49.0,
            "longitude": 10.0,
        },
        frozenset({"energy"}),
    )


def test_canopy_release_requires_an_existing_resident_project(tmp_path: Path) -> None:
    repo = open_catalog(tmp_path / "offers.sqlite3")
    assert repo.project_detail(PROJECT_ID) is None
    assert repo.resident_projects(OWNER) == []
    assert repo.offer(PROJECT_ID, "1") is None


def test_canopy_release_preserves_resident_profile_and_archives_offer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "offers.sqlite3"
    repo = open_catalog(db)
    original = resident_proposal(repo, monkeypatch)
    assert repo.offer(PROJECT_ID) is None

    repo = open_catalog(db)
    expected = original | {"name": TITLE, "offer_version": 1}
    assert repo.project_detail(PROJECT_ID) == expected
    assert repo.resident_projects(OWNER) == [{"id": PROJECT_ID, "name": TITLE}]
    offer = repo.offer(PROJECT_ID)
    assert offer is not None
    assert offer["project_name"] == TITLE and offer["version"] == 1
    assert (offer["currency"], offer["unit_price_minor"], offer["target_minor"]) == (
        "EUR",
        2500,
        4_800_000,
    )
    assert offer == repo.offer(PROJECT_ID, "1")
    restart = open_catalog(db)
    assert restart.project_detail(PROJECT_ID) == expected
    assert [item for item in restart.current_offers() if item["project_id"] == PROJECT_ID] == [
        offer
    ]
    assert restart.offer(PROJECT_ID, "2") is None


@pytest.mark.parametrize(
    ("project_id", "owner", "title"),
    [
        ("resident-" + "1" * 32, OWNER, OLD_TITLE),
        (PROJECT_ID, "OtherGrower", OLD_TITLE),
        (PROJECT_ID, OWNER, "West Market Canopy"),
    ],
)
def test_canopy_release_leaves_other_proposals_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, project_id: str, owner: str, title: str
) -> None:
    repo = open_catalog(tmp_path / "offers.sqlite3")
    original = resident_proposal(repo, monkeypatch, project_id, owner, title)
    restart = open_catalog(repo.database)
    assert restart.project_detail(project_id) == original
    assert restart.offer(project_id, "1") is None


def test_canopy_release_keeps_previously_published_terms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = open_catalog(tmp_path / "offers.sqlite3")
    resident_proposal(repo, monkeypatch)
    terms = repo.offer("mill-roof")
    assert terms is not None
    existing = repo.create_offer(PROJECT_ID, terms | {"unit_price_minor": 1800})
    original = repo.project_detail(PROJECT_ID)
    restart = open_catalog(repo.database)
    assert restart.project_detail(PROJECT_ID) == original
    assert restart.offer(PROJECT_ID) == restart.offer(PROJECT_ID, "1") == existing
    assert restart.offer(PROJECT_ID, "2") is None


def test_canopy_release_requires_the_recorded_owner_to_match_the_public_author(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = open_catalog(tmp_path / "offers.sqlite3")
    original = resident_proposal(repo, monkeypatch)
    with closing(sqlite3.connect(repo.database)) as db, db:
        db.execute(
            "UPDATE resident_projects SET username = ? WHERE project_id = ?",
            ("OtherGrower", PROJECT_ID),
        )
    restart = open_catalog(repo.database)
    assert restart.project_detail(PROJECT_ID) == original
    assert restart.offer(PROJECT_ID) is None
