import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import pytest

from citizienshares.offer_repository import OfferRepository, ProjectConflictError, Record
from citizienshares.project_submission import normalize_submission

CATEGORIES = frozenset({"social-events", "energy"})
PAYLOAD: Record = {
    "request_id": "2c7f0b56-109a-4597-9346-8ea711014dc9",
    "name": " Repair Café ",
    "category": "social-events",
    "village": "Feldheim",
    "purpose": "Repair everyday items together.",
    "operations": "Residents would share a workbench and tools.",
    "benefit": "More household items could be repaired locally.",
    "latitude": 52.013,
    "longitude": 12.818,
}


def open_catalog(root: Path) -> OfferRepository:
    return OfferRepository(root / "village.sqlite3", root / "projects.json", root / "offers")


@pytest.fixture
def repo(tmp_path: Path) -> OfferRepository:
    (tmp_path / "projects.json").write_text('[{"id":"seed","name":"Seed project"}]')
    return open_catalog(tmp_path)


def test_proposal_details_idempotency_and_account_scoping(repo: OfferRepository) -> None:
    project = repo.publish_project("Juniper", PAYLOAD, CATEGORIES)
    pid = project["id"]
    assert re.fullmatch(r"resident-[0-9a-f]{32}", pid)
    assert project["name"] == "Repair Café" and project["village"] == "Feldheim"
    assert project["source"] == "resident" and project["submitted_by"] == "Juniper"
    assert project["shape"] == "Proposed site" and project["detail"] == PAYLOAD["purpose"]
    assert project["geometry"] == {"type": "Point", "coordinates": [12.818, 52.013]}
    assert "request_id" not in project and "offer_version" not in project
    assert project["profile"] == {
        "operations": PAYLOAD["operations"],
        "purpose": PAYLOAD["purpose"],
        "benefit": PAYLOAD["benefit"],
        "risk": "",
        "metric": "",
        "participation": "",
        "milestones": [],
    }
    equivalent = PAYLOAD | {
        "request_id": PAYLOAD["request_id"].upper(),
        "name": "Repair Cafe\u0301",
        "region": " ",
        "country": " ",
        "risk": "  ",
        "milestones": [],
    }
    assert {"region", "country"}.isdisjoint(normalize_submission(equivalent, CATEGORIES))
    assert repo.publish_project("juniper", equivalent, CATEGORIES) == project
    with pytest.raises(ProjectConflictError):
        repo.publish_project("Juniper", PAYLOAD | {"latitude": 24}, CATEGORIES)
    another = repo.publish_project("Rowan", PAYLOAD, CATEGORIES)
    assert another["id"] != pid
    assert repo.resident_projects("JUNIPER") == [{"id": pid, "name": "Repair Café"}]
    assert repo.resident_projects("Rowan") == [{"id": another["id"], "name": "Repair Café"}]
    assert repo.has_project("seed") and repo.has_project(pid)
    assert (
        repo.project_detail("seed") == {"id": "seed", "name": "Seed project"}
        and repo.project_detail(pid) == project
    )
    assert not repo.has_project("unknown") and repo.project_detail("unknown") is None
    assert repo.resident_projects("Oak") == []


def test_concurrent_retries_publish_one_project_across_instances(
    repo: OfferRepository, tmp_path: Path
) -> None:
    second = open_catalog(tmp_path)

    def publish(index: int) -> str:
        repository = second if index % 2 else repo
        return str(repository.publish_project("Rowan", PAYLOAD, CATEGORIES)["id"])

    with ThreadPoolExecutor(max_workers=6) as workers:
        ids = set(workers.map(publish, range(12)))
    assert len(ids) == 1
    assert [project["id"] for project in repo.projects()] == ["seed", ids.pop()]


def test_proposals_and_archived_offer_survive_catalog_upgrades(
    tmp_path: Path, repo: OfferRepository
) -> None:
    # Upgrade an existing catalog that predates proposals.
    with closing(sqlite3.connect(repo.database)) as db, db:
        db.execute("DROP TABLE resident_projects")
    repository = open_catalog(tmp_path)
    second = open_catalog(tmp_path)
    first = repository.publish_project("Juniper", PAYLOAD, CATEGORIES)
    later = second.publish_project(
        "Juniper", PAYLOAD | {"request_id": str(uuid4()), "name": "Second site"}, CATEGORIES
    )
    assert first["id"] in {row["id"] for row in second.eligible_projects()}
    assert second.offer(first["id"]) is None
    terms = json.loads(
        (
            Path(__file__).resolve().parents[1] / "src/citizienshares/offers/mill-roof/1.json"
        ).read_text()
    )
    archived = second.create_offer("seed", terms)
    assert second.project_detail("seed") == {
        "id": "seed",
        "name": "Seed project",
        "offer_version": 1,
    }
    published = second.create_offer(first["id"], terms)
    (tmp_path / "projects.json").write_text('[{"id":"new"},{"id":"next"}]')
    reopened = open_catalog(tmp_path)
    assert [row["id"] for row in reopened.projects()] == ["new", "next", first["id"], later["id"]]
    assert [row["id"] for row in reopened.eligible_projects()] == ["new", "next", later["id"]]
    assert reopened.current_offers() == [published] and reopened.offer(first["id"]) == published
    assert (reopened.project_detail(first["id"]) or {})["offer_version"] == 1
    assert not reopened.has_project("seed") and reopened.offer("seed", "1") == archived
    assert reopened.resident_projects("Juniper") == [
        {"id": later["id"], "name": "Second site"},
        {"id": first["id"], "name": "Repair Café"},
    ]
    # A colliding seed release fails atomically without replacing the resident or its offer.
    (tmp_path / "projects.json").write_text(
        json.dumps([{"id": first["id"], "name": "Colliding sample"}])
    )
    with pytest.raises(ValueError, match="resident project"):
        open_catalog(tmp_path)
    assert reopened.offer(first["id"]) == published and reopened.has_project("new")


@pytest.mark.parametrize(
    "changes",
    [
        {"request_id": "invalid"},
        {"request_id": "00000000-0000-1000-8000-000000000000"},
        {"name": "xx"},
        {"name": "x" * 101},
        {"village": " "},
        {"region": "x" * 81},
        {"region": None},
        {"country": "x" * 81},
        {"country": None},
        {"operations": " "},
        {"benefit": "x" * 701},
        {"category": "invented"},
        {"purpose": "bad\ud800unicode"},
        {"milestones": "abc"},
        {"milestones": ["x"] * 4},
        {"milestones": ["x" * 181]},
        {"risk": None},
        {"metric": "x" * 701},
        {"latitude": True},
        {"latitude": "52"},
        {"latitude": 91},
        {"longitude": 181},
        {"latitude": float("inf")},
        {"longitude": float("nan")},
        {"source": "issuer"},
        {"submitted_by": "someone"},
        {"offer_version": 1},
        {"unit_price_minor": 123},
    ],
)
def test_bad_proposals_do_not_enter_public_catalog(repo: OfferRepository, changes: Record) -> None:
    with pytest.raises(ValueError):
        repo.publish_project("Rowan", PAYLOAD | changes, CATEGORIES)
    assert [project["id"] for project in repo.projects()] == ["seed"]
    assert repo.resident_projects("Rowan") == []
