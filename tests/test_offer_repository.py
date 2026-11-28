import json
from concurrent.futures import ThreadPoolExecutor
from importlib.resources import files
from pathlib import Path

import pytest

from citizienshares.offer_repository import OfferRepository, Record


def write_catalog(root: Path, version: int) -> Path:
    path = root / "projects.json"
    path.write_text(
        json.dumps([{"id": "mill", "offer_version": version}, {"id": "other"}]), encoding="utf-8"
    )
    return path


def publish_fixture(root: Path, version: int, price: int, **updates: object) -> Record:
    path = root / "offers" / "mill" / f"{version}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    sample = files("citizienshares").joinpath("offers", "mill-roof", "1.json")
    record: Record = json.loads(sample.read_text(encoding="utf-8"))
    record.update(project_id="mill", version=version, unit_price_minor=price)
    record.update(updates)
    path.write_text(json.dumps(record), encoding="utf-8")
    return record


def test_concurrent_initialization_and_version_reads(tmp_path: Path) -> None:
    database = tmp_path / "database" / "offers.sqlite3"
    catalog = write_catalog(tmp_path, 1)
    first = publish_fixture(tmp_path, 1, 2500)
    with ThreadPoolExecutor(max_workers=4) as workers:
        instances = [
            workers.submit(OfferRepository, database, catalog, tmp_path / "offers")
            for _ in range(4)
        ]
        readers = [future.result() for future in instances]
    assert all(repository.current_offers() == readers[0].current_offers() for repository in readers)
    assert readers[0].offer("mill") == first

    second = publish_fixture(tmp_path, 2, 3000)
    write_catalog(tmp_path, 2)
    OfferRepository(database, catalog, tmp_path / "offers")
    assert readers[0].current_offers() == [second]
    assert readers[0].offer("mill", "1") == first
    assert readers[0].offer("other") is None

    # Starting an older release against the same database must keep the newer published version.
    write_catalog(tmp_path, 1)
    reopened = OfferRepository(database, catalog, tmp_path / "offers")
    assert reopened.projects() == [{"id": "mill", "offer_version": 2}, {"id": "other"}]
    assert reopened.offer("mill") == reopened.offer("mill", "2")

    for active in [[{"id": "mill"}], [{"id": "other"}]]:
        catalog.write_text(json.dumps(active), encoding="utf-8")
        OfferRepository(database, catalog, tmp_path / "offers")
        assert reopened.projects() == active
        assert reopened.current_offers() == []
        assert reopened.offer("mill") is None
        assert reopened.offer("mill", "2") == second


def test_seed_is_atomic_and_preserves_issued_versions(tmp_path: Path) -> None:
    database = tmp_path / "offers.sqlite3"
    catalog = write_catalog(tmp_path, 1)
    publish_fixture(tmp_path, 1, 2500)
    repository = OfferRepository(database, catalog, tmp_path / "offers")
    original = repository.offer("mill")
    # Version two and the new project must both roll back when version three is missing.
    catalog.write_text(
        json.dumps([{"id": "new-project"}, {"id": "mill", "offer_version": 3}]), encoding="utf-8"
    )
    publish_fixture(tmp_path, 2, 4000)
    with pytest.raises(FileNotFoundError):
        OfferRepository(database, catalog, tmp_path / "offers")
    assert repository.offer("mill", "2") is None
    assert repository.projects() == [{"id": "mill", "offer_version": 1}, {"id": "other"}]

    publish_fixture(tmp_path, 1, 5000)
    with pytest.raises(ValueError, match="version 1 changed"):
        OfferRepository(database, catalog, tmp_path / "offers")
    assert repository.offer("mill", "1") == original


@pytest.mark.parametrize(
    "updates",
    [
        {"project_id": "other"},
        {"currency": "USD"},
        {"version": True},
        {"target_minor": 2**53},
        {"minimum_units": 0},
        {"unit_price_minor": 2.5},
        {"minimum_raise_minor": 100_000_000},
        {"minimum_units": 100_000_000},
        {"closes_on": "2026-02-30"},
        {"closes_on": "2026-01-01"},
        {"published_on": "20260901"},
        {"risk": " "},
        {"revenue_model": None},
        {"milestones": []},
        {"milestones": [" "]},
    ],
)
def test_invalid_offer_is_not_published(tmp_path: Path, updates: dict[str, object]) -> None:
    catalog = write_catalog(tmp_path, 1)
    original = publish_fixture(tmp_path, 1, 2500)
    record = {**original, **updates}
    (tmp_path / "offers/mill/1.json").write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError):
        OfferRepository(tmp_path / "db.sqlite3", catalog, tmp_path / "offers")


@pytest.mark.parametrize(
    "projects",
    [
        [{"id": "a"}, {"id": "a"}],
        [{"id": "../outside"}],
        [{"id": 3}],
        [{"id": "a", "offer_version": False}],
        [{"id": "a", "offer_version": 0}],
    ],
)
def test_invalid_catalog_is_rejected(tmp_path: Path, projects: list[dict[str, object]]) -> None:
    catalog = tmp_path / "projects.json"
    catalog.write_text(json.dumps(projects), encoding="utf-8")
    with pytest.raises(ValueError):
        OfferRepository(tmp_path / "db.sqlite3", catalog, tmp_path / "offers")
