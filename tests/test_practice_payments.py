import sqlite3
from collections.abc import Iterator
from contextlib import closing

import pytest

from citizienshares import practice_payments as payments
from citizienshares import practice_receipts


@pytest.fixture
def db() -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.row_factory = sqlite3.Row
        connection.executescript(
            practice_receipts.SCHEMA + practice_receipts.WITHDRAWAL_SCHEMA + payments.SCHEMA
        )
        connection.execute("BEGIN IMMEDIATE")
        yield connection


def notify(
    db: sqlite3.Connection,
    event: str = "event1",
    payment: str = "payment1",
    amount: int = 6000,
    kind: str = "cleared",
    reference: str = "receipt1",
    currency: str = "EUR",
) -> dict[str, object]:
    return payments.record_payment(
        db,
        event_id=event,
        payment_id=payment,
        reference=reference,
        amount_minor=amount,
        currency=currency,
        kind=kind,
    )


def test_split_payments_and_duplicate_notifications(db: sqlite3.Connection) -> None:
    def match() -> payments.Reconciliation:
        return payments.reconciliation(db, "receipt1", 10_000)

    assert match()["status"] == "missing"
    first = notify(db)
    assert notify(db) == first
    notify(db, event="second-clearance-notice")
    assert (match()["status"], match()["cleared_minor"]) == ("short", 6000)
    notify(db, event="event2", payment="payment2", amount=4000)
    assert (match()["status"], match()["cleared_minor"]) == ("matched", 10_000)
    notify(db, event="event3", payment="payment3", amount=50)
    assert (match()["status"], match()["cleared_minor"]) == ("overpaid", 10_050)
    notify(db, event="reversal", payment="payment2", amount=4000, kind="reversed")
    assert match() == {
        "status": "reversed",
        "currency": "EUR",
        "cleared_minor": 6050,
        "reversed_minor": 4000,
    }


def test_reversals_can_arrive_first(db: sqlite3.Connection) -> None:
    reversal = notify(db, kind="reversed")
    notify(db, event="cleared-later")
    notify(db, event="another-reversal", kind="reversed")
    assert notify(db, kind="reversed") == reversal
    result = payments.reconciliation(db, "receipt1", 6000)
    assert (result["status"], result["cleared_minor"], result["reversed_minor"]) == (
        "reversed",
        0,
        6000,
    )


def test_immutable_event_and_payment_identity(db: sqlite3.Connection) -> None:
    notify(db)
    with pytest.raises(ValueError, match="event ID"):
        notify(db, payment="different-payment")
    with pytest.raises(ValueError, match="event ID"):
        notify(db, kind="reversed")
    with pytest.raises(ValueError, match="payment ID"):
        notify(db, event="new-event", reference="wrong-receipt")
    with pytest.raises(ValueError, match="payment ID"):
        notify(db, amount=60)
    assert db.execute("SELECT COUNT(*) FROM practice_payments").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM practice_payment_events").fetchone()[0] == 1


def test_input_validation(db: sqlite3.Connection) -> None:
    for invalid in (0, -1, True, 2**53):
        with pytest.raises(ValueError, match="amount"):
            notify(db, amount=invalid)
    with pytest.raises(ValueError, match="EUR"):
        notify(db, currency="USD")
    with pytest.raises(ValueError, match="reversed"):
        notify(db, kind="pending")
    with pytest.raises(ValueError, match="ID"):
        notify(db, event="")
    with pytest.raises(ValueError, match="reference"):
        notify(db, reference="\n")


def test_report_lists_withdrawn_receipts_and_unmatched_funds(db: sqlite3.Connection) -> None:
    db.execute(
        """INSERT INTO practice_receipts VALUES
           (1,1,'key1','receipt1','mill-roof','Mill roof solar','solar',1,4,2500,10000,
            'EUR','2026-11-28T12:00:00Z','2026-12-02T12:00:00Z')"""
    )
    db.execute("INSERT INTO practice_withdrawals VALUES ('receipt1','2026-11-29T12:00:00Z')")
    notify(db, amount=10_000)
    notify(db, event="e2", payment="p2", reference="unrecognized")
    report = payments.report(db)
    [subscription] = report["subscriptions"]
    assert (
        subscription["status"],
        subscription["withdrawn_at"],
        subscription["cleared_minor"],
    ) == (
        "matched",
        "2026-11-29T12:00:00Z",
        10_000,
    )
    [unmatched] = report["unmatched"]
    assert (unmatched["reference"], unmatched["status"], unmatched["cleared_minor"]) == (
        "unrecognized",
        "unmatched",
        6000,
    )


def test_clearance_limit_preserves_a_returnable_net_amount(db: sqlite3.Connection) -> None:
    maximum = 2**53 - 1
    notify(db, amount=maximum)
    with pytest.raises(ValueError, match="cleared total"):
        notify(db, event="overflow", payment="extra", amount=1)
    notify(db, event="undo", kind="reversed", amount=maximum)
    notify(db, event="replacement", payment="extra", amount=1)
    assert payments.reconciliation(db, "receipt1", 1)["cleared_minor"] == 1
