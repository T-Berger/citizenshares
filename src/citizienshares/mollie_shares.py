"""Account-owned hosted test payments for the current published share offers."""

import os
import re
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from werkzeug.wrappers import Request

from . import practice_closing
from .offer_repository import OfferRepository, Record, positive_integer, share_quantity_range
from .participation import Result
from .sandbox import NO_PAYMENT_METHODS_ENABLED, payment_method_setup_message, valid_test_key

PAYMENTS = "https://api.mollie.com/v2/payments"
ROUTE = re.compile(r"mollie-share-checkouts(?:/(MS-[0-9a-f]{32}))?")
PAYMENT_ID = re.compile(r"tr_[A-Za-z0-9]{1,128}")
SCHEMA = """
CREATE TABLE IF NOT EXISTS mollie_share_checkouts (
    reference TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    confirmation_key TEXT NOT NULL, project_id TEXT NOT NULL, project_name TEXT NOT NULL,
    offer_id TEXT NOT NULL, version INTEGER NOT NULL, units INTEGER NOT NULL,
    unit_price_minor INTEGER NOT NULL, amount_minor INTEGER NOT NULL, currency TEXT NOT NULL,
    created INTEGER NOT NULL, redirect_url TEXT NOT NULL,
    payment_id TEXT UNIQUE, profile TEXT, UNIQUE(user_id,confirmation_key)
);
"""
FIELDS = (
    "reference",
    "project_id",
    "project_name",
    "offer_id",
    "version",
    "units",
    "unit_price_minor",
    "amount_minor",
    "currency",
)
SELECTION = ("project_id", "offer_id", "version", "units")
STATUSES = {"open", "pending", "authorized", "paid", "canceled", "expired", "failed"}
# Mollie's idempotency cache lasts one hour. Never replay an uncertain creation after it expires.
RETRY_SECONDS = 55 * 60


def test_checkout_configured() -> bool:
    return valid_test_key(os.environ.get("MOLLIE_TEST_API_KEY", ""))


def offer_is_open(offer: Record, now: int | None = None) -> bool:
    today = (
        (datetime.now(UTC) if now is None else datetime.fromtimestamp(now, UTC)).date().isoformat()
    )
    published: str = offer["published_on"]
    closes: str = offer["closes_on"]
    return offer["currency"] == "EUR" and published <= today <= closes


def checkout_unavailable(
    project: Record | None,
    offer: Record | None,
    is_closed: Callable[[str, int], bool],
    now: int | None = None,
) -> tuple[str, int] | None:
    if project is None or project.get("source") == "public_reference" or offer is None:
        return "This project has no published offer eligible for a test share payment.", 404
    if not offer_is_open(offer, now):
        return "This offer is outside its subscription period.", 409
    if not test_checkout_configured():
        return "Hosted test checkout is unavailable. The server needs a Mollie test API key.", 503
    if is_closed(project["id"], offer["version"]):
        return "This practice offer has already closed.", 409
    return None


def _return_origin(request: Request) -> str | None:
    if urlsplit(request.host_url).hostname in {"127.0.0.1", "localhost", "::1"}:
        return request.host_url.rstrip("/")
    railway = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "citizenshares-production.up.railway.app")
    origin = os.environ.get("CITIZENSHARES_PUBLIC_URL", "https://" + railway).rstrip("/")
    if re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", origin):
        return origin
    return None


def _checkout_url(value: object) -> bool:
    if not isinstance(value, str) or any(ord(c) <= 32 or c == "\\" for c in value):
        return False
    url = urlsplit(value)
    return (
        url.scheme == "https"
        and url.username is None
        and url.password is None
        and url.port in (None, 443)
        and (
            url.hostname == "www.mollie.com"
            and url.path.startswith("/checkout/")
            or url.hostname == "checkout.mollie.com"
            and url.path.startswith("/")
        )
    )


def _reserve(
    db: sqlite3.Connection,
    user_id: int,
    data: Record,
    repository: OfferRepository,
    request: Request,
    now: int,
) -> tuple[sqlite3.Row | None, Result | None]:
    project_id, offer_id, units, version, key = (
        data.get(k) for k in ("project_id", "offer_id", "units", "version", "confirmation_key")
    )
    if (
        data.keys() != {*SELECTION, "confirmation_key"}
        or not isinstance(project_id, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]+", project_id)
        or not isinstance(offer_id, str)
        or not offer_id.strip()
        or not positive_integer(units)
        or not positive_integer(version)
        or not isinstance(key, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", key)
    ):
        return None, (
            {"error": "Provide a project, offer, version, whole share quantity and retry key."},
            400,
        )
    row = db.execute(
        "SELECT * FROM mollie_share_checkouts WHERE user_id=? AND confirmation_key=?",
        (user_id, key),
    ).fetchone()
    if row is not None:
        if any(data[k] != row[k] for k in SELECTION):
            return None, ({"error": "This retry key belongs to a different share selection."}, 409)
        return row, None
    project = repository.project_detail(project_id)
    offer = repository.offer(project_id)
    issue = checkout_unavailable(project, offer, partial(practice_closing.is_closed, db), now)
    if issue:
        reason, status = issue
        return None, ({"error": reason}, status)
    assert offer is not None
    if offer["version"] != version or offer["offer_id"] != offer_id:
        return None, ({"error": "The offer has changed. Review the current terms."}, 409)
    minimum, maximum = share_quantity_range(offer)
    if not minimum <= units <= maximum:
        return None, (
            {"error": f"Choose between {minimum} and {maximum} shares for this offer."},
            400,
        )
    origin = _return_origin(request)
    if origin is None:
        return None, ({"error": "The server needs a valid public checkout return URL."}, 503)
    reference = "MS-" + uuid4().hex
    redirect = f"{origin}/projects/{project_id}/offer?mollie_share={reference}"
    db.execute(
        """INSERT INTO mollie_share_checkouts
           (reference,user_id,confirmation_key,project_id,project_name,offer_id,version,units,
            unit_price_minor,amount_minor,currency,created,redirect_url)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            reference,
            user_id,
            key,
            project_id,
            offer["project_name"],
            offer_id,
            version,
            units,
            offer["unit_price_minor"],
            units * offer["unit_price_minor"],
            offer["currency"],
            now,
            redirect,
        ),
    )
    created: sqlite3.Row = db.execute(
        "SELECT * FROM mollie_share_checkouts WHERE reference=?", (reference,)
    ).fetchone()
    return created, None


def _amount(row: sqlite3.Row) -> dict[str, str]:
    euros, cents = divmod(row["amount_minor"], 100)
    return {"currency": row["currency"], "value": f"{euros}.{cents:02d}"}


def _verify(payment: object, row: sqlite3.Row) -> tuple[str, str, str, str | None]:
    if not isinstance(payment, dict):
        raise ValueError
    payment_id = payment.get("id")
    profile = payment.get("profileId")
    status = payment.get("status")
    if (
        payment.get("resource") != "payment"
        or payment.get("mode") != "test"
        or not isinstance(payment_id, str)
        or not PAYMENT_ID.fullmatch(payment_id)
        or row["payment_id"] not in (None, payment_id)
        or not isinstance(profile, str)
        or not re.fullmatch(r"pfl_[A-Za-z0-9]{1,128}", profile)
        or row["profile"] not in (None, profile)
        or payment.get("amount") != _amount(row)
        or payment.get("metadata") != {"share_test": row["reference"]}
        or not isinstance(status, str)
        or status not in STATUSES
    ):
        raise ValueError
    href = None
    if status == "open":
        links = payment.get("_links")
        checkout = links.get("checkout") if isinstance(links, dict) else None
        href = checkout.get("href") if isinstance(checkout, dict) else None
        if not _checkout_url(href):
            raise ValueError
    return payment_id, profile, status, href


def handle(
    db: sqlite3.Connection,
    user_id: int,
    data: Record,
    repository: OfferRepository,
    request: Request,
    reference: str | None,
    now: int,
) -> Result:
    key = os.environ.get("MOLLIE_TEST_API_KEY", "")
    if not valid_test_key(key):
        return {"error": "Mollie test checkout needs a server test key."}, 503
    if reference:
        row = db.execute(
            "SELECT * FROM mollie_share_checkouts WHERE user_id=? AND reference=?",
            (user_id, reference),
        ).fetchone()
        if row is None:
            return {"error": "Test checkout not found."}, 404
        if not row["payment_id"]:
            return {
                "error": "The original checkout has not returned. Retry the same selection."
            }, 409
    else:
        row, error = _reserve(db, user_id, data, repository, request, now)
        if error is not None:
            return error
        assert row is not None
    # Persist the intent before contacting the provider. Do not hold a database lock across HTTP.
    db.commit()
    headers = {"Authorization": f"Bearer {key}"}
    try:
        with httpx.Client(timeout=10) as client:
            if row["payment_id"]:
                response = client.get(f"{PAYMENTS}/{row['payment_id']}", headers=headers)
            else:
                if now - row["created"] >= RETRY_SECONDS:
                    return {
                        "error": "This attempt needs reconciliation in the Mollie test dashboard."
                    }, 409
                name = row["project_name"][:120]
                response = client.post(
                    PAYMENTS,
                    headers={**headers, "Idempotency-Key": row["reference"]},
                    json={
                        "description": f"CitizenShares test: {row['units']} shares in {name}",
                        "amount": _amount(row),
                        "redirectUrl": row["redirect_url"],
                        "metadata": {"share_test": row["reference"]},
                    },
                )
            response.raise_for_status()
            payment_id, profile, status, href = _verify(response.json(), row)
    except (httpx.HTTPError, ValueError) as exc:
        if message := payment_method_setup_message(exc):
            if not row["payment_id"]:
                return {"error": message, "code": NO_PAYMENT_METHODS_ENABLED}, 503
            return {"error": message}, 503
        return {
            "error": "Could not verify this test checkout with Mollie. Retry the same selection."
        }, 502
    if not row["payment_id"]:
        try:
            result = db.execute(
                """UPDATE mollie_share_checkouts SET payment_id=?,profile=? WHERE reference=?
                   AND (payment_id IS NULL OR (payment_id=? AND profile=?))""",
                (payment_id, profile, row["reference"], payment_id, profile),
            )
        except sqlite3.IntegrityError:
            return {"error": "Mollie returned a payment assigned to another test checkout."}, 502
        if result.rowcount != 1:
            return {"error": "Mollie returned an inconsistent payment for this checkout."}, 502
    return {
        "checkout": {
            **{k: row[k] for k in FIELDS},
            "mode": "test",
            "status": status,
            "checkout_url": href,
        }
    }, (200 if row["payment_id"] else 201)
