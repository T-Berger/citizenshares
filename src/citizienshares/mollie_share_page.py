"""Explicit test checkout and payment-status views for a single project."""

import re
import sqlite3
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import quote, urlencode

from werkzeug.exceptions import NotFound
from werkzeug.wrappers import Request, Response

from . import mollie_shares, practice_closing
from .accounts import account_database, account_database_path
from .offer_repository import OfferRepository, Record, share_quantity_range
from .responses import LAYOUT, page_response


def _closing_record_exists(project_id: str, version: int) -> bool:
    # Browsing a public project should not create a resident account database.
    if not account_database_path().is_file():
        return False
    with account_database() as db:
        return practice_closing.is_closed(db, project_id, version)


def _unavailable_reason(project: Record, offer: Record | None) -> str:
    try:
        issue = mollie_shares.checkout_unavailable(project, offer, _closing_record_exists)
    except (sqlite3.Error, OSError):
        return "The test checkout is temporarily unavailable."
    return issue[0] if issue else ""


def _euros(amount_minor: int) -> str:
    euros, cents = divmod(amount_minor, 100)
    return f"€{euros:,}.{cents:02d}"


def project_page(
    file: Path,
    project: Record,
    repository: OfferRepository,
    *,
    organizer_enabled: bool,
    portfolio: str,
) -> Response:
    terms = ""
    if "offer_version" in project:
        offer = repository.offer(project["id"], str(project["offer_version"]))
        if offer is not None:
            minimum, _ = share_quantity_range(offer)
            price_minor = offer["unit_price_minor"]
            path = f"/projects/{quote(project['id'], safe='')}/offer"
            version_query = urlencode({"version": offer["version"]})
            action = ""
            if not _unavailable_reason(project, offer):
                href = escape(f"{path}?mollie_test=1&{version_query}")
                action = (
                    f'<a class="primary-action" id="buy-test-shares" href="{href}" '
                    'aria-describedby="project-share-price">Buy test shares</a>'
                )
            template = (LAYOUT / "project-share-checkout.html").read_text(encoding="utf-8")
            terms = Template(template).substitute(
                offer_href=escape(f"{path}?{version_query}"),
                unit_price=_euros(price_minor),
                minimum_units=f"{minimum:,} {'share' if minimum == 1 else 'shares'}",
                minimum_amount=_euros(minimum * price_minor),
                checkout_action=action,
            )
    page = page_response(file, organizer_enabled=organizer_enabled, portfolio=portfolio)
    page.set_data(page.get_data(as_text=True).replace("<!-- project-share-checkout -->", terms))
    page.cache_control.no_store = True
    return page


def share_checkout_page(request: Request, repository: OfferRepository, project_id: str) -> Response:
    project = repository.project_detail(project_id)
    if project is None:
        raise NotFound()
    offer = repository.offer(project_id)
    reference = request.args.get("mollie_share", "")
    returning = "mollie_share" in request.args
    available = False
    reason = ""
    if returning:
        if not re.fullmatch(r"MS-[0-9a-f]{32}", reference):
            reason = "This test payment reference is invalid."
    else:
        reason = _unavailable_reason(project, offer)
        if (
            not reason
            and offer
            and request.args.getlist("version") not in ([], [str(offer["version"])])
        ):
            reason = (
                "The selected terms have changed. Review the current offer before starting a test."
            )
        available = not reason

    minimum, maximum = share_quantity_range(offer) if offer else (1, 0)
    terms = offer or {}
    page = page_response(LAYOUT / "mollie-share.html")
    page.set_data(
        Template(page.get_data(as_text=True)).substitute(
            project=escape(project_id),
            project_name=escape(project["name"]),
            issuer=escape(terms.get("issuer", "")),
            offer_id=escape(terms.get("offer_id", "")),
            version=str(terms.get("version", "")),
            price=str(terms.get("unit_price_minor", 0)),
            minimum=str(minimum),
            maximum=str(maximum),
            reference=escape(reference) if returning and not reason else "",
            available="true" if available else "false",
            reason=reason,
            overview_hidden="" if offer and not returning else "hidden",
            form_hidden="" if available else "hidden",
            back=f"/projects/{project_id}" + ("/offer" if offer else ""),
            back_name="View offer terms" if offer else "View project",
        )
    )
    page.headers["Cache-Control"] = "no-store"
    page.headers["Referrer-Policy"] = "no-referrer"
    page.headers["X-Robots-Tag"] = "noindex, nofollow"
    return page
