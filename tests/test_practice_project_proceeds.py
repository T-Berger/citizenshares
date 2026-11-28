import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from werkzeug.test import Client

from citizienshares.accounts import account_database, account_database_path
from citizienshares.map_server import create_app, offer_repository

PATH = "/api/v1/practice/project-proceeds"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Client:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path / "accounts"))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    return Client(create_app())


def test_directory_proceeds_leave_absent_and_pre_closing_ledgers_untouched(client: Client) -> None:
    empty = {"currency": "EUR", "projects": {}}
    path = account_database_path()
    assert client.get(PATH).get_json() == empty
    assert not path.parent.exists()

    path.parent.mkdir()
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA user_version=4")
    assert client.get(PATH).get_json() == empty
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4
        assert db.execute("SELECT COUNT(*) FROM sqlite_schema").fetchone()[0] == 0


def test_public_totals_count_finalized_versions_of_listed_offers(client: Client) -> None:
    catalog = offer_repository()
    with closing(sqlite3.connect(catalog.database)) as db, db:
        db.execute("UPDATE projects SET position=NULL WHERE project_id='events-hall'")
        db.execute("UPDATE projects SET publishes_offer=0 WHERE project_id='local-farm'")
    with account_database() as db:
        for project, version, proceeds in (
            ("mill-roof", 1, 10000),
            ("mill-roof", 2, 12500),
            ("fieldlink", 1, 0),
            ("events-hall", 1, 40000),
            ("local-farm", 1, 50000),
        ):
            summary = {"proceeds_minor": proceeds, "committed_minor": 90000, "withdrawn_minor": 500}
            db.execute(
                "INSERT INTO practice_closings VALUES (?, ?, ?)",
                (project, version, json.dumps(summary)),
            )
    expected = {
        "currency": "EUR",
        "projects": {
            "mill-roof": {"closing_count": 2, "proceeds_minor": 22500},
            "fieldlink": {"closing_count": 1, "proceeds_minor": 0},
        },
    }
    result = client.get(PATH).get_json()
    assert result == expected
    detail = client.get("/api/v1/projects/mill-roof/reporting").get_json()
    assert detail["proceeds_minor"] == result["projects"]["mill-roof"]["proceeds_minor"]
    assert client.post(PATH).status_code == 405


def test_unreadable_ledger_returns_unavailable_instead_of_zero(client: Client) -> None:
    path = account_database_path()
    path.parent.mkdir()
    path.write_bytes(b"damaged SQLite file")
    response = client.get(PATH)
    assert response.status_code == 503
    assert "projects" not in response.get_json()
