import argparse
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from test_practice_receipts import HEADERS, register
from werkzeug.test import Client

from citizienshares import community_cli
from citizienshares.accounts import BASE, account_database
from citizienshares.map_server import create_app

SOLAR = BASE + "/community/mill-roof"
SHOP = BASE + "/community/village-grocery"


@pytest.fixture(autouse=True)
def directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CITIZENSHARES_DB_PATH", raising=False)


def desk(*arguments: str) -> int:
    parser = argparse.ArgumentParser()
    community_cli.add_parser(parser.add_subparsers())
    return community_cli.run(parser.parse_args(["community", *arguments]))


def start(days: int = 10) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat(timespec="seconds")


def test_meetings_changes_cancellations_and_optional_appeal() -> None:
    visitor = Client(create_app())
    references = [
        p["id"]
        for p in visitor.get("/projects.json").get_json()
        if p.get("source") == "public_reference"
    ]
    assert references
    project = references[0]
    assert (
        desk(
            "poll",
            project,
            "--question",
            "Which evening?",
            "--option",
            "Friday",
            "--option",
            "Saturday",
        )
        == 1
    )
    assert visitor.get(f"/projects/{project}").status_code == 200
    assert visitor.get(BASE + f"/community/{project}").get_json()["polls"] == []
    assert visitor.get(SOLAR).get_json()["appeal"]["href"] == "/projects/mill-roof/appeal"
    assert visitor.get(SHOP).get_json()["appeal"] is None
    assert visitor.get(BASE + "/community/unknown").status_code == 404
    first, changed = start(), start(12)
    meeting = [
        "meeting",
        "mill-roof",
        "--title",
        "Solar open evening",
        "--starts",
        first,
        "--zone",
        "UTC",
        "--venue",
        "Example Hall",
        "--accessibility",
        "Step-free entrance",
        "--contact",
        "Solar information desk",
    ]
    assert desk(*meeting) == 0
    listing = visitor.get(SOLAR).get_json()["meetings"][0]
    assert (listing["venue"], listing["zone"], listing["accessibility"], listing["contact"]) == (
        "Example Hall",
        "UTC",
        "Step-free entrance",
        "Solar information desk",
    )
    assert listing["cancelled"] is False
    assert (
        desk(
            "reschedule",
            "mill-roof",
            "1",
            "--starts",
            changed,
            "--zone",
            "UTC",
            "--notice",
            "Building work",
        )
        == 0
    )
    assert desk("cancel", "mill-roof", "1", "--notice", "Hall unavailable") == 0
    meeting_after = visitor.get(SOLAR).get_json()["meetings"][0]
    assert datetime.fromisoformat(meeting_after["starts"]) == datetime.fromisoformat(changed)
    assert meeting_after["cancelled"]
    assert len(meeting_after["notices"]) == 2
    assert "Building work" in meeting_after["notices"][0]["notice"]
    assert meeting_after["notices"][1]["notice"] == "Hall unavailable"
    assert datetime.fromisoformat(meeting_after["notices"][1]["posted"]).utcoffset() == timedelta(0)
    assert (
        visitor.post(SOLAR, json={"title": "Impersonated organizer"}, headers=HEADERS).status_code
        == 405
    )


def test_claim_release_race_privacy_and_contact_expiry() -> None:
    visitor = Client(create_app())
    coordinator, unrelated = register("ExampleCoordinator"), register("OtherCoordinator")
    residents = [register("ExampleElm"), register("ExampleOak")]
    options = ["--starts", start(), "--zone", "UTC", "--places", "1"]
    assert (
        desk(
            "volunteer",
            "mill-roof",
            "--task",
            "Set out chairs",
            "--coordinator",
            "MissingUser",
            *options,
        )
        == 1
    )
    assert (
        desk(
            "volunteer",
            "mill-roof",
            "--task",
            "Set out chairs",
            "--coordinator",
            "ExampleCoordinator",
            *options,
        )
        == 0
    )
    assert (
        desk(
            "volunteer",
            "village-grocery",
            "--task",
            "Set up tables",
            "--coordinator",
            "OtherCoordinator",
            *options,
        )
        == 0
    )
    target = SOLAR + "/volunteers/1"
    contact = {"contact": "Example desk, room 2"}
    assert visitor.put(target, json=contact, headers=HEADERS).status_code == 401
    assert residents[0].put(target, json=contact).status_code == 403
    assert (
        residents[0]
        .put(target, json=contact, headers=HEADERS | {"X-Draft-Owner": "SomeoneElse"})
        .status_code
        == 409
    )

    def claim(resident: Client) -> int:
        return resident.put(target, json=contact, headers=HEADERS).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(claim, residents))
    assert sorted(statuses) == [200, 409]
    winner, loser = residents[statuses.index(200)], residents[statuses.index(409)]
    assert claim(winner) == 200
    public = visitor.get(SOLAR)
    assert public.cache_control.no_store
    task = public.get_json()["volunteers"][0]
    assert task["remaining"] == 0 and task["coordinator"] == "ExampleCoordinator"
    for client in (visitor, loser, unrelated):
        assert contact["contact"] not in client.get(SOLAR).get_data(as_text=True)
    private = winner.get(SOLAR).get_json()["volunteers"][0]
    assert private["my_contact"] == contact["contact"] and "volunteers" not in private
    assert datetime.fromisoformat(private["delete_after"]) - datetime.fromisoformat(
        private["starts"]
    ) == timedelta(days=7)
    assert (
        coordinator.get(SOLAR).get_json()["volunteers"][0]["volunteers"][0]["contact"]
        == contact["contact"]
    )
    assert winner.delete(target, json={}, headers=HEADERS).status_code == 200
    assert loser.put(target, json=contact, headers=HEADERS).status_code == 200
    assert winner.put(SHOP + "/volunteers/1", json=contact, headers=HEADERS).status_code == 404
    with account_database() as db:
        db.execute(
            "UPDATE village_tasks SET starts=0,delete_after=? WHERE id=1", (int(time.time()),)
        )
    assert contact["contact"] not in coordinator.get(SOLAR).get_data(as_text=True)
    with account_database() as db:
        assert db.execute("SELECT COUNT(*) FROM village_bookings").fetchone()[0] == 0


def test_advisory_poll_counts_one_resident_once_and_publishes_dated_response() -> None:
    visitor, elm, oak = Client(create_app()), register("PollElm"), register("PollOak")
    assert (
        desk(
            "poll",
            "village-grocery",
            "--question",
            "When should we meet?",
            "--option",
            "Morning",
            "--option",
            "Evening",
        )
        == 0
    )
    target = SHOP + "/polls/1"
    assert visitor.put(target, json={"choice": 0}, headers=HEADERS).status_code == 401
    assert elm.put(target, json={"choice": True}, headers=HEADERS).status_code == 400
    for choice in (0, 1, 1):
        assert elm.put(target, json={"choice": choice}, headers=HEADERS).status_code == 200
    assert oak.put(target, json={"choice": 1}, headers=HEADERS).status_code == 200
    assert elm.get(SHOP).get_json()["polls"][0]["my_choice"] == 1
    assert "my_choice" not in visitor.get(SHOP).get_json()["polls"][0]
    assert desk("respond", "village-grocery", "1", "--response", "Evenings it is.") == 1
    assert desk("close-poll", "village-grocery", "1") == 0
    assert elm.put(target, json={"choice": 0}, headers=HEADERS).status_code == 409
    assert desk("respond", "village-grocery", "1", "--response", "Evenings it is.") == 0
    result = visitor.get(SHOP).get_json()["polls"][0]
    assert result["counts"] == [0, 2] and result["response"] == "Evenings it is."
    assert datetime.fromisoformat(result["closed"]) <= datetime.fromisoformat(result["responded"])
    assert elm.get(BASE + "/practice-receipts").get_json() == {"receipts": []}
