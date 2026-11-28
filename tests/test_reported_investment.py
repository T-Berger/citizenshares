from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from werkzeug.test import Client

from citizienshares.map_server import create_app


def test_reported_investment_reaches_the_directory_and_profile(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    client = Client(create_app())
    projects = client.get("/projects.json").get_json()
    investments = {}
    for project in projects:
        if "reported_investment" not in project:
            continue
        assert project["source"] == "public_reference"
        report = project["reported_investment"]
        assert type(report["amount_minor"]) is int and report["amount_minor"] > 0
        assert report["currency"] in {"EUR", "GBP"}
        assert report["label"].strip()
        source = urlsplit(report["source_url"])
        assert source.scheme == "https" and source.hostname
        if "as_of" in report:
            assert date.fromisoformat(report["as_of"]).isoformat() == report["as_of"]
        profile = client.get("/api/v1/projects/" + project["id"]).get_json()
        assert profile["reported_investment"] == report
        investments[project["id"]] = report

    # Keep actual subscriptions separate from the initial target and mixed funding.
    exelby = investments["exelby-green-dragon"]
    assert (exelby["amount_minor"], exelby["currency"]) == (25_000_000, "GBP")
    # An open campaign reports the amount subscribed at the recorded observation date.
    hennebont = investments["hennebont-ping-center-solar"]
    assert (hennebont["amount_minor"], hennebont["as_of"]) == (745_000, "2026-11-28")
    assert "cloughjordan-community-farm" not in investments  # Equipment grants
    assert "les-pressoirs-de-la-tille" not in investments  # Reward donations
