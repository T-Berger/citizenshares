"""Walk the fictional investment pilot through its local application and provider desks."""

import hashlib
import json
import os
import secrets
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from werkzeug.test import Client

from . import (
    charity,
    local_chain,
    practice_agreements,
    practice_closing,
    practice_register,
    practice_reporting,
)
from .accounts import BASE, account_database
from .map_server import MAP_ASSETS, PACKAGE, create_app
from .offer_repository import OfferRepository, Record
from .practice_settlement import apply_payment

PROJECT = "mill-roof"
OFFER = "/api/v1/projects/mill-roof/offer"
RECEIPTS = BASE + "/practice-receipts"
HEADERS = {"X-CSRF-Protection": "1", "Origin": "http://localhost"}


def verify(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


@contextmanager
def isolated(root: Path, *, appeal: bool) -> Iterator[None]:
    root.mkdir()
    # The local CLI temporarily overrides every writable application database destination.
    with patch.dict(
        os.environ,
        {
            "CITIZENSHARES_DATA_DIR": str(root),
            "CITIZENSHARES_DB_PATH": str(root / "offers.sqlite3"),
            "CITIZENSHARES_ORGANIZER_PASSWORD": "",
            "CITIZENSHARES_DISABLE_SAMPLE_APPEALS": "0" if appeal else "1",
        },
    ):
        yield


def register(client: Client, username: str) -> None:
    response = client.post(
        BASE + "/register",
        headers=HEADERS,
        json={"username": username, "password": secrets.token_urlsafe(24)},
    )
    verify(response.status_code == 201, "The fictional resident could not register.")


def subscribe(client: Client, terms: Record, units: int) -> Record:
    payload = {
        "project_id": PROJECT,
        "offer_id": terms["offer_id"],
        "version": terms["version"],
        "units": units,
        "confirmation_key": uuid4().hex,
    }
    response = client.post(RECEIPTS, headers=HEADERS, json=payload)
    verify(response.status_code == 201, "Practice subscription confirmation failed.")
    receipt: Record = response.get_json()["receipt"]
    retry = client.post(RECEIPTS, headers=HEADERS, json=payload)
    verify(retry.get_json().get("receipt") == receipt, "Subscription retry changed the receipt.")
    verify(
        receipt["version"] == terms["version"]
        and receipt["amount_minor"] == units * terms["unit_price_minor"],
        "Receipt differs from the selected archived terms.",
    )
    return receipt


def withdraw(client: Client, receipt: Record) -> None:
    action = RECEIPTS + "/" + receipt["reference"] + "/withdraw"
    response = client.post(action, headers=HEADERS, json={})
    verify(
        response.status_code == 200 and bool(response.get_json()["receipt"]["withdrawn_at"]),
        "The resident could not retrieve a dated withdrawal.",
    )


def solar_discovery(root: Path) -> Record:
    with isolated(root, appeal=False):
        resident = Client(create_app())
        project = next(
            row for row in resident.get("/projects.json").get_json() if row["id"] == PROJECT
        )
        terms: Record = resident.get(
            OFFER + "/versions/" + str(project["offer_version"])
        ).get_json()
        verify(
            bool(terms["risk"])
            and terms["unit_price_minor"] == 2500
            and terms["minimum_raise_minor"] == 6_000_000,
            "The directory should resolve the real archived solar example and downside.",
        )
        verify(
            resident.get(BASE + "/community/mill-roof").get_json()["appeal"] is None
            and resident.get("/projects/mill-roof/appeal").status_code == 404,
            "The first solar walkthrough must run with the appeal absent.",
        )
        register(resident, "ExampleSolarReader")
        receipt = subscribe(resident, terms, 1)
        withdraw(resident, receipt)
        return {
            "project": project["name"],
            "terms_version": terms["version"],
            "price_minor": receipt["amount_minor"],
            "risk_read": terms["risk"],
            "one_share_withdrawn": True,
        }


def fixture_repository(root: Path, today: datetime) -> OfferRepository:
    # These two dated €10 editions exist only in this temporary repository.
    directory = root / "fixtures" / PROJECT
    directory.mkdir(parents=True)
    project = next(
        p for p in json.loads((MAP_ASSETS / "projects.json").read_text()) if p["id"] == PROJECT
    )
    project.update(offer_version=2, name="Mill roof solar closing rehearsal")
    catalog = root / "catalog.json"
    catalog.write_text(json.dumps([project]))
    template = json.loads((PACKAGE / "offers/mill-roof/2.json").read_text())
    for version, minimum in ((1, 10000), (2, 20000)):
        terms = template | {
            "offer_id": "solar-closing-rehearsal",
            "project_name": project["name"],
            "version": version,
            "issuer": "Fictional Solar Rehearsal Company",
            "published_on": (today - timedelta(days=1)).date().isoformat(),
            "closes_on": (today + timedelta(days=1)).date().isoformat(),
            "unit_price_minor": 1000,
            "minimum_units": 1,
            "minimum_raise_minor": minimum,
            "target_minor": 30000,
            "use_of_proceeds": "Illustrative commissioning costs for the closing exercise.",
            "missed_minimum": f"Return practice funds below the €{minimum // 100} minimum.",
            "fees": "No practice subscription fee.",
        }
        (directory / f"{version}.json").write_text(json.dumps(terms))
    return OfferRepository(root / "offers.sqlite3", catalog, directory.parent)


def pay(db: sqlite3.Connection, receipt: Record, kind: str) -> None:
    reference = receipt["reference"]
    event = {
        "reference": reference,
        "event_id": reference + "-" + kind,
        "payment_id": reference + "-payment",
        "amount_minor": receipt["amount_minor"],
        "currency": "EUR",
        "kind": kind,
    }
    apply_payment(db, event)
    apply_payment(db, event)


def confirm_return(db: sqlite3.Connection, receipt: Record, now: int) -> None:
    reference = receipt["reference"]
    verify(
        practice_closing.return_state(db, reference)["pending_minor"] == 10000,
        "Expected a €100 practice return awaiting provider confirmation.",
    )
    update = {"reference": reference, "event_id": reference + "-return", "amount_minor": 10000}
    for expected in (201, 200):
        _, status = practice_closing.confirm_return(db, update, now)
        verify(status == expected, "The provider return or its replay failed.")
    verify(
        practice_closing.return_state(db, reference)["confirmed_minor"] == 10000,
        "Return was not confirmed exactly once.",
    )


def closing_case(
    repository: OfferRepository, residents: list[Client], version: int, now: int
) -> Record:
    terms = residents[0].get(f"{OFFER}/versions/{version}").get_json()
    withdrawn, failed, cleared = [subscribe(person, terms, 10) for person in residents]
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        for receipt in (withdrawn, failed, cleared):
            pay(db, receipt, "cleared")
        pay(db, failed, "reversed")
    withdraw(residents[0], withdrawn)
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        confirm_return(db, withdrawn, now)
        successful = version == 1
        instruction = {
            "project_id": PROJECT,
            "version": version,
            "decision": "successful" if successful else "unsuccessful",
        }
        result, status = practice_closing.close_offer(db, repository, instruction, now)
        verify(status == 201, "The provider could not close the practice offer.")
        verify(
            practice_closing.close_offer(db, repository, instruction, now + 1) == (result, 200),
            "Replaying a close changed the settlement.",
        )
        summary: Record = dict(result["closing"])
        verify(
            summary["committed_minor"] == 30000
            and summary["withdrawn_minor"] == 10000
            and summary["eligible_minor"] == 10000
            and summary["proceeds_minor"] == (10000 if successful else 0)
            and summary["issued_units"] == 0,
            "The closing totals did not isolate the withdrawn, reversed and matched subscriptions.",
        )
        export, status = practice_closing.allotments(db, PROJECT, version)
        if successful:
            verify(
                status == 200
                and export["allotments"]
                == [{"reference": cleared["reference"], "units": 10, "amount_minor": 10000}],
                "The successful export should contain exactly one eligible order.",
            )
        else:
            verify(
                status == 409 and "allotments" not in export,
                "A failed close produced an allotment.",
            )
            confirm_return(db, cleared, now)
    confirmed_returns = []
    for client, receipt, payment, expected_return in zip(
        residents,
        (withdrawn, failed, cleared),
        ("matched", "reversed", "matched"),
        (10000, 0, 0 if successful else 10000),
        strict=True,
    ):
        records = client.get(BASE + "/practice-settlement").get_json()["subscriptions"]
        own = next(record for record in records if record["reference"] == receipt["reference"])
        verify(
            own["payment_status"] == payment
            and own["allotted_units"] is None
            and own["closing_status"] == ("successful" if successful else "failed")
            and own["return_minor"] == expected_return
            and own["return_status"] == ("confirmed" if expected_return else "none"),
            "The resident's payment, return or closing status differs from the provider record.",
        )
        if expected_return:
            confirmed_returns.append(expected_return)
    summary["confirmed_returns_minor"] = confirmed_returns
    return summary


def issue_and_report(repository: OfferRepository, terms: Record, now: int) -> None:
    registrar, issuer, reviewer = (secrets.token_urlsafe(24) for _ in range(3))
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        # Exercise the contract's own cap independently of the ten-unit class to be issued.
        try:
            local_chain.execute(
                "register-chain.mjs",
                {
                    "seed": secrets.token_hex(32),
                    "cap": 9,
                    "holders": [1],
                    "entries": [
                        {
                            "id": 1,
                            "kind": "issue",
                            "instruction": "cap-trial",
                            "destination": 1,
                            "units": 10,
                        }
                    ],
                },
            )
        except ValueError as error:
            verify(
                "Issue cap exceeded" in str(error),
                "The over-cap transaction was rejected for another reason.",
            )
        else:
            raise RuntimeError("The registrar accepted an over-cap issuance.")
        verify(
            practice_register.outstanding(db, terms) == 0, "Rejected issuance changed the register."
        )
        practice_register.configure(db, terms, 10, registrar)
        verify(
            practice_register.issue(db, terms, registrar, now)["issued_now"] == 10,
            "Ten units were not issued.",
        )
        verify(
            practice_register.issue(db, terms, registrar, now)["issued_now"] == 0,
            "The export was issued twice.",
        )
        try:
            practice_register.transfer(
                db,
                terms,
                reviewer,
                "refused-transfer",
                "ExampleHolder",
                "ExampleWithdrawer",
                1,
                now,
            )
        except PermissionError:
            pass
        else:
            raise RuntimeError("An unauthorized transfer changed the register.")
        practice_register.reconcile(db, terms, registrar, "ExampleHolder", 10, now)
        practice_agreements.configure(db, terms, issuer, reviewer)
        practice_agreements.publish(
            db,
            repository,
            PROJECT,
            1,
            issuer,
            "submit",
            "solar-inspection",
            "Fictional commissioning inspection supplied.",
            evidence=hashlib.sha256(b"Example commissioning inspection").hexdigest(),
        )
        practice_agreements.publish(
            db,
            repository,
            PROJECT,
            1,
            reviewer,
            "accept",
            "accepted-inspection",
            "Independent reviewer accepted the fictional commissioning inspection.",
        )
        verify(
            practice_register.outstanding(db, terms) == 10,
            "The milestone approval changed issued shares.",
        )
        published = datetime.fromtimestamp(now, UTC)
        practice_reporting.publish(
            db,
            terms,
            registrar,
            "operating",
            "solar-first-report",
            {
                "published_on": published.date().isoformat(),
                "period_start": (published - timedelta(days=2)).date().isoformat(),
                "period_end": (published - timedelta(days=1)).date().isoformat(),
                "forecast_kwh": 1200,
                "actual_kwh": 1140,
                "decision_ref": "accepted-inspection",
            },
            now,
        )


def investment_snapshot(residents: list[Client]) -> Record:
    withdrawn, failed, holder = residents
    for person in (withdrawn, failed):
        verify(
            person.get(BASE + "/holdings").get_json()["holdings"] == [],
            "Ineligible subscription acquired shares.",
        )
    holdings = holder.get(BASE + "/holdings").get_json()["holdings"]
    verify(
        len(holdings) == 1 and holdings[0]["units"] == 10 and holdings[0]["status"] == "confirmed",
        "The reconciled holder cannot see their ten shares.",
    )
    report = holder.get("/api/v1/projects/mill-roof/reporting").get_json()
    verify(
        report["issued_units"] == 10
        and report["proceeds_minor"] == 10000
        and report["committed_minor"] == 60000,
        "Public aggregate figures diverged from the two closing scenarios.",
    )
    notice: Record = next(
        (entry for entry in report["notices"] if entry["kind"] == "operating"), {}
    )
    verify(
        notice.get("actual_kwh") == 1140
        and notice.get("forecast_kwh") == 1200
        and notice.get("decision_ref") == "accepted-inspection",
        "First operating report was not published.",
    )
    return {key: report[key] for key in ("committed_minor", "proceeds_minor", "issued_units")} | {
        "holder_units": holdings[0]["units"],
        "voting": holdings[0]["voting"],
        "forecast_kwh": notice["forecast_kwh"],
        "actual_kwh": notice["actual_kwh"],
    }


def gift_variant() -> Record:
    key = secrets.token_urlsafe(32)
    with account_database() as db:
        db.execute("BEGIN IMMEDIATE")
        gift = charity.checkout(db, PROJECT, key)
        charity.simulate_checkout(db, PROJECT, key, "paid")
        charity.confirm_payment(db, gift["reference"])
        charity.adjust(db, gift["reference"], "solar-gift-refund", "refund", 500, "pending")
        charity.adjust(db, gift["reference"], "solar-gift-refund", "refund", 500, "confirmed")
        statement = charity.statement(db, PROJECT)
        verify(
            statement["gift_count"] == statement["refund_count"] == 1
            and statement["gross_minor"] == statement["refund_minor"] == 500
            and statement["retained_minor"] == 0,
            "The separate charity statement failed to reconcile.",
        )
        return statement


def investment_run(root: Path, *, appeal: bool) -> Record:
    with isolated(root, appeal=appeal):
        start = datetime.now(UTC)
        repository = fixture_repository(root, start)
        application = create_app(repository=repository)
        residents = [Client(application) for _ in range(3)]
        for person, name in zip(
            residents, ("ExampleWithdrawer", "ExampleReversal", "ExampleHolder"), strict=True
        ):
            register(person, name)
        link = residents[0].get(BASE + "/community/mill-roof").get_json()["appeal"]
        verify(bool(link) == appeal, "The community appeal did not match the selected scenario.")
        closed = int((start + timedelta(days=6)).timestamp())
        summaries = [closing_case(repository, residents, version, closed) for version in (1, 2)]
        terms = residents[2].get(OFFER + "/versions/1").get_json()
        issue_and_report(repository, terms, closed + 3 * 86400)
        snapshot = investment_snapshot(residents)
        statement = gift_variant() if appeal else None
        verify(
            investment_snapshot(residents) == snapshot,
            "A charitable gift changed investment records.",
        )
        return {"investment": snapshot, "closings": summaries, "charity_statement": statement}


def rehearse() -> Record:
    with TemporaryDirectory(prefix="village-practice-pilot-") as folder:
        root = Path(folder)
        solar = solar_discovery(root / "published-solar")
        without = investment_run(root / "without-appeal", appeal=False)
        with_gift = investment_run(root / "with-appeal", appeal=True)
        verify(
            without["investment"] == with_gift["investment"],
            "The two pilot runs produced different investment outcomes.",
        )
        return {
            "published_solar": solar,
            "without_appeal": without,
            "with_appeal": with_gift,
            "investment_records_match": True,
        }


def run() -> int:
    try:
        result = rehearse()
    except (RuntimeError, ValueError, PermissionError, OSError, sqlite3.Error) as error:
        print(f"Practice rehearsal failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0
