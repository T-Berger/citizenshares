import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from citizienshares import practice_closing as closing_desk
from citizienshares import (
    practice_payments,
    practice_receipts,
    practice_register,
    practice_reporting,
)
from citizienshares.map_server import PACKAGE
from citizienshares.offer_repository import OfferRepository

CLOSE = {"project_id": "mill-roof", "version": 1, "decision": "successful"}
NOW = int(datetime(2027, 1, 10, tzinfo=UTC).timestamp())


@pytest.fixture
def ledger() -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript(
            "PRAGMA foreign_keys=ON; CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT);"
            "INSERT INTO users VALUES (1, 'SolarAlice'), (2, 'SolarBen');"
            + practice_receipts.SCHEMA
            + practice_receipts.WITHDRAWAL_SCHEMA
            + practice_payments.SCHEMA
            + closing_desk.SCHEMA
            + practice_register.SCHEMA
            + practice_reporting.VISIBILITY_SCHEMA
        )
        db.execute("BEGIN IMMEDIATE")
        yield db


@pytest.fixture
def offers(tmp_path: Path) -> OfferRepository:
    terms = json.loads((PACKAGE / "offers/mill-roof/1.json").read_text())
    terms.update(
        published_on="2027-01-01",
        closes_on="2027-01-05",
        unit_price_minor=1000,
        minimum_raise_minor=10000,
        minimum_units=1,
        target_minor=20000,
    )
    archive = tmp_path / "offers/mill-roof"
    archive.mkdir(parents=True)
    (archive / "1.json").write_text(json.dumps(terms))
    (archive / "2.json").write_text(
        json.dumps(terms | {"version": 2, "minimum_raise_minor": 20000})
    )
    catalog = tmp_path / "projects.json"
    catalog.write_text(json.dumps([{"id": "mill-roof", "offer_version": 2}]))
    return OfferRepository(tmp_path / "offers.sqlite3", catalog, archive.parent)


def order(db: sqlite3.Connection, reference: str, version: int = 1, units: int = 10) -> None:
    db.execute(
        """INSERT INTO practice_receipts
           (user_id, confirmation_key, reference, project_id, project_name, offer_id, version,
            units, unit_price_minor, amount_minor, currency, confirmed_at, withdrawal_deadline)
           VALUES (1, ?, ?, 'mill-roof', 'Mill roof solar', 'mill-roof-ordinary', ?, ?,
                   1000, ?, 'EUR', '2027-01-05T07:00:00Z', '2027-01-09T07:00:00Z')""",
        (reference, reference, version, units, units * 1000),
    )


def payment(db: sqlite3.Connection, reference: str, amount: int, kind: str = "cleared") -> None:
    practice_payments.record_payment(
        db,
        event_id=f"{reference}-{kind}",
        payment_id=f"{reference}-payment",
        reference=reference,
        amount_minor=amount,
        currency="EUR",
        kind=kind,
    )


@pytest.mark.parametrize("decision", ["successful", "unsuccessful"])
def test_progress_uses_current_offer_and_final_closing_proceeds(
    ledger: sqlite3.Connection, offers: OfferRepository, decision: str
) -> None:
    order(ledger, "older-edition")
    for reference in ("first", "second", "unpaid", "withdrawn", "late"):
        order(ledger, reference, version=2)
    ledger.execute("INSERT INTO practice_withdrawals VALUES ('withdrawn', '2027-01-06T00:00:00Z')")
    ledger.execute(
        "UPDATE practice_receipts SET confirmed_at='2027-01-06T00:00:00Z' WHERE reference='late'"
    )
    report, status = practice_reporting.public_reporting(ledger, offers, "mill-roof")
    assert status == 200
    assert report["committed_minor"] == 60000 and report["withdrawn_minor"] == 10000
    current = report["current_offer"]
    assert current["version"] == 2 and current["offer_id"] == "mill-roof-ordinary"
    assert current["unit_price_minor"] == 1000 and current["target_minor"] == 20000
    assert current["committed_minor"] == 30000 and current["proceeds_minor"] is None

    payment(ledger, "first", 10000)
    if decision == "successful":
        payment(ledger, "second", 10000)
    closing = CLOSE | {"version": 2, "decision": decision}
    assert closing_desk.close_offer(ledger, offers, closing, NOW)[1] == 201
    resolved, _ = practice_reporting.public_reporting(ledger, offers, "mill-roof")
    assert resolved["current_offer"] == current | {
        "status": decision,
        "proceeds_minor": 20000 if decision == "successful" else 0,
    }


@pytest.mark.parametrize(("version", "decision"), [(1, "successful"), (2, "unsuccessful")])
def test_archived_closings_and_independent_simulated_returns(
    ledger: sqlite3.Connection, offers: OfferRepository, version: int, decision: str
) -> None:
    db = ledger
    for reference in ("withdrawn", "unpaid", "paid"):
        order(db, reference, version)
    payment(db, "paid", 10000)
    payment(db, "withdrawn", 10000)
    db.execute("INSERT INTO practice_withdrawals VALUES ('withdrawn', '2027-01-06T00:00:00Z')")
    closing_desk.sync_return(db, "withdrawn")
    assert closing_desk.return_state(db, "withdrawn")["pending_minor"] == 10000
    confirmation = {"event_id": "first-return", "reference": "withdrawn", "amount_minor": 10000}
    assert closing_desk.confirm_return(db, confirmation, NOW - 1)[1] == 201
    instruction = CLOSE | {"version": version, "decision": decision}
    response, status = closing_desk.close_offer(db, offers, instruction, NOW)
    assert status == 201
    summary = response["closing"]
    assert isinstance(summary, dict)
    assert summary["issued_units"] == 0
    assert summary["committed_minor"] == 30000 and summary["withdrawn_minor"] == 10000
    assert summary["eligible_minor"] == 10000
    assert closing_desk.close_offer(db, offers, instruction, NOW + 1) == (response, 200)
    assert closing_desk.return_state(db, "withdrawn")["pending_minor"] == 0
    assert closing_desk.confirm_return(db, confirmation, NOW + 1)[1] == 200
    assert closing_desk.confirm_return(db, confirmation | {"amount_minor": 1}, NOW)[1] == 409
    assert closing_desk.return_state(db, "unpaid")["required_minor"] == 0
    export, export_status = closing_desk.allotments(db, "mill-roof", version)
    if decision == "successful":
        assert summary["proceeds_minor"] == 10000 and export_status == 200
        assert export["allotments"] == [{"reference": "paid", "amount_minor": 10000, "units": 10}]
        assert closing_desk.allotments(db, "mill-roof", version) == (export, 200)
        assert closing_desk.return_state(db, "paid")["pending_minor"] == 0
    else:
        assert (
            summary["proceeds_minor"] == 0 and export_status == 409 and "allotments" not in export
        )
        assert closing_desk.return_state(db, "paid")["pending_minor"] == 10000
        paid_return = confirmation | {"event_id": "paid-return", "reference": "paid"}
        assert closing_desk.confirm_return(db, paid_return | {"amount_minor": 999}, NOW)[1] == 409
        assert closing_desk.confirm_return(db, paid_return, NOW)[1] == 201
        assert closing_desk.return_state(db, "paid")["confirmed_minor"] == 10000


def test_close_waits_for_end_of_day_and_reflection_and_requires_matching_decision(
    ledger: sqlite3.Connection, offers: OfferRepository
) -> None:
    order(ledger, "paid")
    payment(ledger, "paid", 10000)
    for date in ("2027-01-05T23:59:59Z", "2027-01-09T06:59:59Z"):
        assert (
            closing_desk.close_offer(
                ledger, offers, CLOSE, int(datetime.fromisoformat(date).timestamp())
            )[1]
            == 409
        )
    assert not closing_desk.is_closed(ledger, "mill-roof", 1)
    assert (
        closing_desk.close_offer(ledger, offers, CLOSE | {"decision": "unsuccessful"}, NOW)[1]
        == 409
    )
    deadline = int(datetime.fromisoformat("2027-01-09T07:00:00Z").timestamp())
    assert closing_desk.close_offer(ledger, offers, CLOSE, deadline)[1] == 201
    assert (
        closing_desk.close_offer(ledger, offers, CLOSE | {"decision": "unsuccessful"}, NOW)[1]
        == 409
    )


def test_capped_close_excludes_late_and_unreconciled_orders(
    ledger: sqlite3.Connection, offers: OfferRepository
) -> None:
    for reference, amount in (
        ("short", 5000),
        ("over", 11000),
        ("reversed", 10000),
        ("late", 10000),
        ("first", 10000),
        ("second", 10000),
        ("third", 10000),
    ):
        order(ledger, reference)
        payment(ledger, reference, amount)
    payment(ledger, "reversed", 10000, "reversed")
    ledger.execute(
        "UPDATE practice_receipts SET confirmed_at = '2027-01-06T07:00:00Z' "
        "WHERE reference = 'late'"
    )
    assert closing_desk.close_offer(ledger, offers, CLOSE, NOW)[1] == 201
    export, _ = closing_desk.allotments(ledger, "mill-roof", 1)
    rows = export["allotments"]
    assert isinstance(rows, list)
    assert [row["reference"] for row in rows] == ["first", "second"]
    for reference, expected in (
        ("short", 5000),
        ("over", 11000),
        ("reversed", 0),
        ("late", 10000),
        ("third", 10000),
        ("second", 0),
    ):
        assert closing_desk.return_state(ledger, reference)["pending_minor"] == expected


def test_reversal_removes_outstanding_withdrawal_return(
    ledger: sqlite3.Connection,
) -> None:
    order(ledger, "withdrawn")
    ledger.execute("INSERT INTO practice_withdrawals VALUES ('withdrawn', '2027-01-06T00:00:00Z')")
    payment(ledger, "withdrawn", 5000)
    closing_desk.sync_return(ledger, "withdrawn")
    assert closing_desk.return_state(ledger, "withdrawn")["pending_minor"] == 5000
    payment(ledger, "withdrawn", 5000, "reversed")
    data = {"event_id": "refund", "reference": "withdrawn", "amount_minor": 5000}
    assert closing_desk.confirm_return(ledger, data, NOW)[1] == 409
    assert closing_desk.return_state(ledger, "withdrawn")["required_minor"] == 0
