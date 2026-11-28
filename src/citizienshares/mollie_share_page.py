"""Explicit test checkout and payment-status views for a single project."""

import re
from html import escape
from string import Template

from werkzeug.exceptions import NotFound
from werkzeug.wrappers import Request, Response

from . import mollie_shares, practice_closing
from .accounts import account_database
from .offer_repository import OfferRepository, share_quantity_range
from .responses import LAYOUT, page_response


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
    elif not offer or project.get("source") == "public_reference":
        reason = "This project has no published offer eligible for a test share payment."
    elif request.args.getlist("version") not in ([], [str(offer["version"])]):
        reason = "The selected terms have changed. Review the current offer before starting a test."
    elif not mollie_shares.offer_is_open(offer):
        reason = "This offer is outside its subscription period."
    elif not mollie_shares.test_checkout_configured():
        reason = "Hosted test checkout is unavailable. The server needs a Mollie test API key."
    else:
        with account_database() as db:
            available = not practice_closing.is_closed(db, project_id, offer["version"])
        if not available:
            reason = "This practice offer has already closed."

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
