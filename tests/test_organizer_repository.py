import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from importlib.resources import files
from pathlib import Path
from threading import Barrier

import pytest

from citizienshares.offer_repository import OfferConflictError, OfferRepository, Record


def sample_terms() -> Record:
    sample = files("citizienshares").joinpath("offers", "mill-roof", "1.json")
    record: Record = json.loads(sample.read_text(encoding="utf-8"))
    return record


def repository(root: Path, projects: list[Record]) -> OfferRepository:
    catalog = root / "projects.json"
    catalog.write_text(json.dumps(projects), encoding="utf-8")
    return OfferRepository(root / "offers.sqlite3", catalog, root / "offers")


WORKSHOP = {"id": "workshop", "name": "Village workshop"}
MILL = {"id": "mill-roof", "name": "Mill roof solar", "offer_version": 1}


def test_only_one_concurrent_submission_can_publish(tmp_path: Path) -> None:
    repo = repository(tmp_path, [WORKSHOP])
    assert repo.eligible_projects() == [WORKSHOP]
    ready = Barrier(4)

    def submit(index: int) -> Record | None:
        terms = {**sample_terms(), "issuer": f"Workshop company {index}"}
        ready.wait(timeout=5)
        try:
            return repo.create_offer("workshop", terms)
        except OfferConflictError:
            return None

    with ThreadPoolExecutor(max_workers=4) as workers:
        outcomes = list(workers.map(submit, range(4)))
    published = [offer for offer in outcomes if offer is not None]
    assert len(published) == 1
    assert repo.current_offers() == published
    assert repo.offer("workshop", "1") == published[0]
    assert repo.eligible_projects() == []
    assert repo.projects() == [{**WORKSHOP, "offer_version": 1}]


def test_legacy_catalog_and_organizer_history_survive_reseeding(tmp_path: Path) -> None:
    # The pre-organizer schema already has package-owned projects, versions and the current view.
    source = tmp_path / "offers/mill-roof/1.json"
    source.parent.mkdir(parents=True)
    solar = sample_terms()
    source.write_text(json.dumps(solar), encoding="utf-8")
    previous = repository(tmp_path, [MILL, WORKSHOP])
    with closing(sqlite3.connect(previous.database)) as db, db:
        db.execute("DROP TABLE organizer_offers")

    upgraded = repository(tmp_path, [MILL, WORKSHOP])
    assert upgraded.offer("mill-roof", "1") == solar
    assert upgraded.eligible_projects() == [WORKSHOP]
    with pytest.raises(OfferConflictError):
        upgraded.create_offer("mill-roof", solar)
    supplied = {**solar, "project_name": "Wrong name", "version": 9, "currency": "USD"}
    created = upgraded.create_offer("workshop", supplied)
    assert created["project_id"] == "workshop"
    assert created["project_name"] == WORKSHOP["name"]
    assert created["offer_id"] == "workshop-offer"
    assert created["version"] == 1
    assert created["currency"] == "EUR"

    unlisted_mill = {"id": "mill-roof", "name": "Mill roof solar"}
    reopened = repository(tmp_path, [unlisted_mill, WORKSHOP])
    assert reopened.current_offers() == [created]
    assert reopened.offer("mill-roof") is None
    assert reopened.offer("mill-roof", "1") == solar
    assert reopened.eligible_projects() == []
    with pytest.raises(OfferConflictError):
        reopened.create_offer("mill-roof", solar)

    repository(tmp_path, [unlisted_mill])
    assert reopened.offer("workshop") is None
    assert reopened.offer("workshop", "1") == created
    with pytest.raises(ValueError, match="current village directory"):
        reopened.create_offer("workshop", solar)
    repository(tmp_path, [WORKSHOP])
    assert reopened.offer("workshop") == created


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"issuer": " "}, "issuer"),
        ({"unit_price_minor": False}, "unit price"),
        ({"minimum_units": 0}, "minimum units"),
        ({"minimum_raise_minor": 100_000_000}, "minimum raise"),
        ({"target_minor": 1}, "minimum investment"),
        ({"closes_on": "2026-02-30"}, "closing date"),
        ({"milestones": [""]}, "milestone"),
    ],
)
def test_invalid_organizer_terms_leave_the_project_eligible(
    tmp_path: Path, changes: Record, message: str
) -> None:
    repo = repository(tmp_path, [WORKSHOP])
    with pytest.raises(ValueError, match=message):
        repo.create_offer("workshop", {**sample_terms(), **changes})
    assert repo.offer("workshop", "1") is None
    assert repo.eligible_projects() == [WORKSHOP]
    with pytest.raises(ValueError, match="current village directory"):
        repo.create_offer("unknown", sample_terms())
