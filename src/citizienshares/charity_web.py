"""Public appeal terms and a local, fictional donor checkout."""

import re
import sqlite3
from html import escape
from string import Template
from urllib.parse import urlsplit

from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.wrappers import Request, Response

from . import charity
from .accounts import account_database
from .responses import LAYOUT, json_response, page_response

ROUTE = re.compile(r"(/api/v1)?/projects/([a-z0-9-]+)/appeal(?:/(checkout|receipt|pay|abandon))?")
STATEMENT_ROWS = (
    ("gross_minor", "Confirmed gifts"),
    ("pending_refund_minor", "Pending refunds"),
    ("refund_minor", "Confirmed refunds"),
    ("pending_chargeback_minor", "Pending chargebacks"),
    ("chargeback_minor", "Confirmed chargebacks"),
    ("retained_minor", "Gift funds after refunds and chargebacks"),
    ("fees_minor", "Processing fees"),
    ("net_minor", "Balance after fees"),
)


def _euro(minor: int) -> str:
    euros, cents = divmod(abs(minor), 100)
    return f"{'−' if minor < 0 else ''}€{euros:,}.{cents:02d}"


def _handle(request: Request, project: str, api: bool, action: str | None) -> Response:
    if project not in charity.APPEALS or (action and not api):
        return json_response({"error": "This project has no such appeal resource."}, 404)
    if not charity.appeal_link(project) and action not in {"receipt", "abandon"}:
        return json_response({"error": "This project has no such appeal resource."}, 404)
    allowed = ("POST",) if action else ("GET", "HEAD")
    if request.method not in allowed:
        response = json_response({"error": "Method not allowed."}, 405)
        response.allow.update(allowed)
        return response
    if not action:
        with account_database() as db:
            db.execute("BEGIN")
            enabled = charity.readiness(db, project)["practice_checkout_enabled"]
            statement = charity.statement(db, project)
        appeal = charity.APPEALS[project]
        if api:
            return json_response(
                {
                    "title": appeal["title"],
                    "recipient": appeal["recipient"],
                    "purpose": appeal["purpose"],
                    "target_minor": appeal["target_minor"],
                    "gift_minor": charity.GIFT_MINOR,
                    "fee_minor": charity.FEE_MINOR,
                    "shortfall": appeal["shortfall"],
                    "refund_terms": appeal["refund_terms"],
                    "contact": appeal["contact"],
                    "practice_checkout_enabled": enabled,
                    "statement": statement,
                }
            )
        terms = {k: escape(str(v)) for k, v in appeal.items()}
        terms.update(
            project_url=f"/projects/{project}",
            target=_euro(int(appeal["target_minor"])),
            gift_amount=_euro(charity.GIFT_MINOR),
            fee=_euro(charity.FEE_MINOR),
            disabled="" if enabled else "disabled",
            availability=""
            if enabled
            else "The charity’s practice checkout is currently unavailable.",
            rows="".join(
                f'<div><dt>{label}</dt><dd data-field="{field}">'
                f"{_euro(statement[field])}</dd></div>"
                for field, label in STATEMENT_ROWS
            ),
        )
        page = page_response(LAYOUT / "charity-appeal.html")
        page.set_data(Template(page.get_data(as_text=True)).substitute(terms))
        return page

    secure = request.is_secure or urlsplit(request.host_url).hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }
    origin = ("https://" if secure else "http://") + request.host
    if secure:
        origin = origin.removesuffix(":443")
    if (
        request.headers.get("X-CSRF-Protection") != "1"
        or request.headers.get("Origin", origin) != origin
    ):
        return json_response({"error": "Send a same-origin practice checkout request."}, 403)
    if request.mimetype != "application/json":
        return json_response({"error": "Send an application/json object."}, 415)
    request.max_content_length = 2048
    try:
        data = request.get_json(silent=True)
    except RequestEntityTooLarge:
        return json_response({"error": "Checkout request too large."}, 413)
    except RecursionError:
        return json_response({"error": "Supply a checkout key."}, 400)
    if not isinstance(data, dict) or set(data) != {"key"} or not isinstance(data["key"], str):
        return json_response({"error": "Supply only your practice checkout key."}, 400)
    with account_database() as db:
        db.execute("BEGIN" if action == "receipt" else "BEGIN IMMEDIATE")
        if action == "checkout":
            gift = charity.checkout(db, project, data["key"])
        elif action == "receipt":
            gift = charity.gift_receipt(db, project, data["key"])
        else:
            gift = charity.simulate_checkout(
                db, project, data["key"], "paid" if action == "pay" else "abandoned"
            )
        return json_response({"gift": gift, "statement": charity.statement(db, project)})


def handle_charity(request: Request) -> Response | None:
    match = ROUTE.fullmatch(request.path)
    if not match:
        return None
    try:
        response = _handle(request, match[2], bool(match[1]), match[3])
    except charity.UnverifiedPayment as exc:
        response = json_response({"error": str(exc)}, 503)
    except ValueError as exc:
        response = json_response({"error": str(exc)}, 400)
    except (sqlite3.DatabaseError, OSError):
        response = json_response({"error": "The charity desk is temporarily unavailable."}, 503)
    response.cache_control.no_store = True
    return response
