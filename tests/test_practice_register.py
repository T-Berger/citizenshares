import json
import sqlite3
import sys
import time
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from werkzeug.test import Client

from citizienshares import practice_closing, practice_reporting
from citizienshares import practice_register as registrar
from citizienshares.accounts import BASE, account_database
from citizienshares.map_server import create_app, offer_repository
from citizienshares.offer_repository import Record
from citizienshares.practice_payments import record_payment
from citizienshares.sandbox import main

KEY = "fictional registrar credential"
OTHER = "another local role credential"
HEADERS = {"Origin": "http://localhost", "X-CSRF-Protection": "1"}


@dataclass
class Pilot:
    alice: Client
    ben: Client
    guest: Client
    terms: Record
    receipt: str
    now: int


@pytest.fixture
def pilot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Pilot:
    monkeypatch.setenv("CITIZENSHARES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CITIZENSHARES_DB_PATH", str(tmp_path / "offers.sqlite3"))
    monkeypatch.delenv("CITIZENSHARES_ORGANIZER_PASSWORD", raising=False)
    app = create_app()
    alice, ben, guest = Client(app), Client(app), Client(app)
    for client, username in ((alice, "SolarAlice"), (ben, "SolarBen")):
        response = client.post(
            BASE + "/register",
            json={"username": username, "password": "a fictional solar passphrase"},
            headers=HEADERS,
        )
        assert response.status_code == 201
    company = offer_repository()
    default = company.offer("mill-roof", "1")
    assert default is not None
    today = datetime.now(UTC).date()
    listing = alice.post(
        BASE + "/projects",
        headers=HEADERS,
        json={
            "request_id": str(uuid4()),
            "name": "Fictional orchard solar shed",
            "category": "logistics",
            "village": "Appleford",
            "purpose": "Fit solar panels to a packing shed.",
            "operations": "Sell electricity to the packing cooperative.",
            "benefit": "Power the fictional orchard with local generation.",
            "latitude": 52.01,
            "longitude": 12.81,
        },
    )
    assert listing.status_code == 201
    terms = company.create_offer(
        listing.get_json()["id"],
        default
        | {
            "unit_price_minor": 1000,
            "minimum_units": 1,
            "minimum_raise_minor": 10000,
            "target_minor": 10000,
            "published_on": (today - timedelta(days=1)).isoformat(),
            "closes_on": today.isoformat(),
        },
    )
    now = int(time.time())
    closing = now + 5 * 86400
    reference = alice.post(
        BASE + "/practice-receipts",
        headers=HEADERS,
        json={
            "project_id": terms["project_id"],
            "offer_id": terms["offer_id"],
            "version": 1,
            "units": 10,
            "confirmation_key": "fictional-shareholder-order",
        },
    ).get_json()["receipt"]["reference"]
    cancelled = ben.post(
        BASE + "/practice-receipts",
        headers=HEADERS,
        json={
            "project_id": terms["project_id"],
            "offer_id": terms["offer_id"],
            "version": 1,
            "units": 1,
            "confirmation_key": "fictional-withdrawn-order",
        },
    ).get_json()["receipt"]["reference"]
    assert (
        ben.post(
            f"{BASE}/practice-receipts/{cancelled}/withdraw", headers=HEADERS, json={}
        ).status_code
        == 200
    )
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        record_payment(
            db,
            event_id="paid-01",
            payment_id="payment-01",
            reference=reference,
            amount_minor=10000,
            currency="EUR",
            kind="cleared",
        )
        result, status = practice_closing.close_offer(
            db,
            company,
            {
                "project_id": terms["project_id"],
                "version": 1,
                "decision": "successful",
            },
            closing,
        )
        assert status == 201, result
    return Pilot(alice, ben, guest, terms, reference, closing)


def test_only_designated_registrar_can_issue_eligible_allotments_within_the_cap(
    pilot: Pilot,
) -> None:
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        terms = pilot.terms
        with pytest.raises(ValueError, match="cap"):
            registrar.configure(db, terms, 9, KEY)
        registrar.configure(db, terms, 10, KEY)
        with pytest.raises(PermissionError):
            registrar.issue(db, terms, OTHER, pilot.now)
        with pytest.raises(ValueError, match="cap"):
            registrar.configure(db, terms, 11, KEY)
        assert registrar.outstanding(db, terms) == 0
        assert practice_reporting.issued_for_receipt(db, pilot.receipt) is None


def test_holder_statements_reconciliation_and_aggregate_reporting(pilot: Pilot) -> None:
    terms = pilot.terms
    url = "/api/v1/projects/" + terms["project_id"] + "/reporting"
    private = BASE + "/holdings"
    assert pilot.guest.get(private).status_code == 401
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        registrar.configure(db, terms, 10, KEY)
        assert registrar.issue(db, terms, KEY, pilot.now) == {
            "issued_now": 10,
            "outstanding_units": 10,
        }
        assert registrar.issue(db, terms, KEY, pilot.now + 1)["issued_now"] == 0
        with pytest.raises(PermissionError):
            registrar.transfer(db, terms, OTHER, "move", "SolarAlice", "SolarBen", 3, pilot.now)
        with pytest.raises(ValueError, match="too few"):
            registrar.transfer(db, terms, KEY, "move", "SolarAlice", "SolarBen", 11, pilot.now)
        for _ in range(2):
            registrar.transfer(db, terms, KEY, "move", "SolarAlice", "SolarBen", 3, pilot.now)
        with pytest.raises(ValueError, match="different"):
            registrar.transfer(db, terms, KEY, "move", "SolarAlice", "SolarBen", 4, pilot.now)
        assert registrar.reconcile(db, terms, KEY, "SolarAlice", 6, pilot.now)["matched"] is False
        assert registrar.reconcile(db, terms, KEY, "SolarBen", 3, pilot.now)["matched"] is True
    alice = pilot.alice.get(private).get_json()["holdings"][0]
    ben = pilot.ben.get(private).get_json()["holdings"][0]
    assert alice["status"] == "awaiting_reconciliation" and alice["units"] is None
    assert ben["status"] == "confirmed" and ben["units"] == 3
    assert pilot.receipt not in json.dumps(ben)
    assert pilot.ben.get(private + "?user_id=1").get_json()["holdings"] == [ben]
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        assert registrar.reconcile(db, terms, KEY, "SolarAlice", 7, pilot.now)["matched"] is True
        declaration = {"declared_on": terms["closes_on"], "per_share_minor": 25}
        meeting = {
            "notice_date": terms["closes_on"],
            "meeting_date": terms["closes_on"],
            "record_date": terms["published_on"],
            "instructions": "Use the issuer’s fictional voting desk.",
        }
        assert (
            practice_reporting.holdings(db, registrar.holder(db, "SolarAlice"))["holdings"][0][
                "notices"
            ]
            == []
        )
        for kind, notice in (("distribution", declaration), ("meeting", meeting)):
            practice_reporting.publish(db, terms, KEY, kind, "notice-01", notice, pilot.now)
            practice_reporting.publish(db, terms, KEY, kind, "notice-01", notice, pilot.now)
    alice_response = pilot.alice.get(private)
    alice = alice_response.get_json()["holdings"][0]
    assert alice_response.cache_control.no_store and alice["units"] == 7
    assert (alice["issuer"], alice["share_class"], alice["version"]) == (
        terms["issuer"],
        terms["share_class"],
        1,
    )
    assert alice["issued_at"] and alice["allotments"][0]["reference"] == pilot.receipt
    assert alice["voting"] == terms["voting"] and alice["complaints"]["reference"]
    assert [n["kind"] for n in alice["notices"]] == ["meeting", "distribution"]
    assert alice["notices"][0]["voting"] == terms["voting"]
    assert alice["notices"][0]["share_class"] == terms["share_class"]
    summary = pilot.guest.get(url).get_json()
    assert (
        summary["committed_minor"],
        summary["withdrawn_minor"],
        summary["proceeds_minor"],
        summary["issued_units"],
    ) == (11000, 1000, 10000, 10)
    for private_value in (
        pilot.receipt,
        alice["complaints"]["reference"],
        "SolarAlice",
        "SolarBen",
    ):
        assert private_value not in json.dumps(summary)
    assert "complaints@village-funding.example" in pilot.guest.get(
        "/projects/" + terms["project_id"] + "/offer"
    ).get_data(as_text=True)


def test_corrections_preserve_history_and_original_instruction_replays(pilot: Pilot) -> None:
    t, now = pilot.terms, pilot.now
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        registrar.configure(db, t, 10, KEY)
        registrar.issue(db, t, KEY, now)
        alice = registrar.holder(db, "SolarAlice")
        registrar.reconcile(db, t, KEY, "SolarAlice", 10, now)
        registrar.issue(db, t, KEY, now)
        assert practice_reporting.holdings(db, alice)["holdings"][0]["units"] == 10
        transfer = registrar.transfer(db, t, KEY, "move", "SolarAlice", "SolarBen", 3, now)
        with pytest.raises(ValueError, match="too few"):
            registrar.correct(db, t, KEY, "undo-issue", "issue:" + pilot.receipt, now)
        for _ in range(2):
            registrar.correct(db, t, KEY, "undo-transfer", transfer["instruction"], now)
        with pytest.raises(ValueError, match="already been corrected"):
            registrar.correct(db, t, KEY, "second-correction", transfer["instruction"], now)
        assert registrar.balance(db, t, alice) == 10
        assert (
            practice_reporting.holdings(db, alice)["holdings"][0]["status"]
            == "awaiting_reconciliation"
        )
        registrar.reconcile(db, t, KEY, "SolarAlice", 10, now)
        registrar.correct(db, t, KEY, "undo-transfer", transfer["instruction"], now)
        assert practice_reporting.holdings(db, alice)["holdings"][0]["units"] == 10
        registrar.correct(db, t, KEY, "undo-issue", "issue:" + pilot.receipt, now)
        assert registrar.issue(db, t, KEY, now) == {"issued_now": 0, "outstanding_units": 0}
        assert practice_reporting.issued_for_receipt(db, pilot.receipt) == 0
        assert db.execute("SELECT COUNT(*) FROM practice_register_entries").fetchone()[0] == 4
        assert db.execute("SELECT COUNT(*) FROM practice_receipts").fetchone()[0] == 2


def test_solar_operating_report_requires_approved_commissioning(
    pilot: Pilot, monkeypatch: pytest.MonkeyPatch
) -> None:
    from citizienshares import practice_agreements

    terms = pilot.terms
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        registrar.configure(db, terms, 10, KEY)
        report = {
            "period_start": terms["published_on"],
            "period_end": terms["closes_on"],
            "published_on": terms["closes_on"],
            "forecast_kwh": 100,
            "actual_kwh": 83,
            "decision_ref": "commissioning-01",
        }
        with pytest.raises(ValueError, match="accepted commissioning"):
            practice_reporting.publish(
                db, terms, KEY, "operating", "solar-month", report, pilot.now
            )
        monkeypatch.setattr(
            practice_agreements,
            "approved_decision",
            lambda db, project, version, ref: (
                (project, version, ref) == (terms["project_id"], 1, "commissioning-01")
            ),
        )
        practice_reporting.publish(db, terms, KEY, "operating", "solar-month", report, pilot.now)
        with pytest.raises(ValueError, match="different"):
            practice_reporting.publish(
                db, terms, KEY, "operating", "solar-month", report | {"actual_kwh": 99}, pilot.now
            )
    public = pilot.guest.get("/api/v1/projects/" + terms["project_id"] + "/reporting").get_json()
    item = public["notices"][0]
    assert (item["period_start"], item["forecast_kwh"], item["actual_kwh"]) == (
        terms["published_on"],
        100,
        83,
    )
    assert (
        item["evidence_url"]
        == f"/projects/{terms['project_id']}/agreement#decision-commissioning-01"
    )


@pytest.mark.parametrize("issued", [False, True], ids=["awaiting-registrar", "already-issued"])
def test_later_editions_respect_previously_reserved_class_capacity(
    pilot: Pilot, issued: bool
) -> None:
    initial = pilot.terms
    repository = offer_repository()
    # A higher target in the new edition cannot override an already appointed class cap.
    revised = initial | {
        "version": 2,
        "minimum_raise_minor": 1000,
        "target_minor": 20000 if issued else initial["target_minor"],
    }
    with closing(sqlite3.connect(repository.database)) as archive, archive:
        archive.execute(
            "INSERT INTO offer_versions VALUES (?,2,?)",
            (initial["project_id"], json.dumps(revised)),
        )
    edition_order = {
        "project_id": initial["project_id"],
        "offer_id": initial["offer_id"],
        "version": 2,
        "units": 1,
        "confirmation_key": "second-edition-order",
    }
    record = pilot.ben.post(BASE + "/practice-receipts", json=edition_order, headers=HEADERS)
    assert record.status_code == 201
    reference = record.get_json()["receipt"]["reference"]
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        if issued:
            registrar.configure(db, initial, 10, KEY)
            assert registrar.issue(db, initial, KEY, pilot.now)["outstanding_units"] == 10
        record_payment(
            db,
            event_id="paid-02",
            payment_id="payment-02",
            reference=reference,
            amount_minor=1000,
            currency="EUR",
            kind="cleared",
        )
        close = {"project_id": initial["project_id"], "version": 2, "decision": "successful"}
        assert practice_closing.close_offer(db, repository, close, pilot.now + 1)[1] == 409
        failed, status = practice_closing.close_offer(
            db, repository, close | {"decision": "unsuccessful"}, pilot.now + 1
        )
        assert status == 201 and failed["closing"]["proceeds_minor"] == 0
        assert practice_closing.return_state(db, reference)["pending_minor"] == 1000
        assert practice_closing.allotments(db, initial["project_id"], 2)[1] == 409
        assert registrar.outstanding(db, initial) == (10 if issued else 0)
        assert practice_reporting.issued_for_receipt(db, reference) is None


def test_registrar_cli_uses_the_local_operator_credential(
    pilot: Pilot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = pilot.terms["project_id"]
    monkeypatch.setenv("CITIZENSHARES_PRACTICE_REGISTRAR_KEY", KEY)
    monkeypatch.setattr(
        sys, "argv", ["citizenshares", "practice-register", "configure", project, "1", "10"]
    )
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["cap"] == 10
    monkeypatch.setattr(sys, "argv", ["citizenshares", "practice-register", "issue", project, "1"])
    monkeypatch.setenv("CITIZENSHARES_PRACTICE_REGISTRAR_KEY", OTHER)
    assert main() == 1
    assert "designated local registrar" in capsys.readouterr().err
    monkeypatch.setenv("CITIZENSHARES_PRACTICE_REGISTRAR_KEY", KEY)
    assert main() == 0 and json.loads(capsys.readouterr().out)["issued_now"] == 10
