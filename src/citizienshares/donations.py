"""Create one fixed, fictional Mollie test donation from the website."""

from __future__ import annotations

import os
from html import escape
from pathlib import Path
from string import Template

import httpx
from werkzeug.wrappers import Request, Response

from citizienshares import charity
from citizienshares.accounts import account_database
from citizienshares.responses import LAYOUT, json_response, page_response
from citizienshares.sandbox import create_test_link

CHECKOUT_PATH = "/api/v1/donations/checkout"


def donation_page(file: Path) -> Response:
    practice = ""
    with account_database() as db:
        db.execute("BEGIN")
        if link := charity.appeal_link("mill-roof", charity.active_project_ids(db)):
            terms = charity.appeal_terms(db, "mill-roof")
            template = Template((LAYOUT / "donation-practice.html").read_text(encoding="utf-8"))
            practice = template.substitute(
                href=escape(link["href"]), recipient=escape(terms["recipient"])
            )
    page = page_response(file)
    page.set_data(page.get_data(as_text=True).replace("<!-- practice-appeal -->", practice))
    return page


def _private_response(data: object, status: int) -> Response:
    response = json_response(data, status=status)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def handle_test_checkout(request: Request) -> Response | None:
    if request.path != CHECKOUT_PATH:
        return None
    if request.method != "POST":
        response = _private_response({"error": "Method not allowed."}, status=405)
        response.headers["Allow"] = "POST"
        return response
    if request.headers.get("X-CSRF-Protection") != "1":
        return _private_response({"error": "Reload the page and try again."}, status=403)

    api_key = os.environ.get("MOLLIE_TEST_API_KEY", "")
    if not api_key:
        return _private_response(
            {"error": "Test checkout is not configured. Add MOLLIE_TEST_API_KEY on the server."},
            503,
        )

    try:
        with httpx.Client(timeout=10) as client:
            checkout_url = create_test_link(client, api_key)
    except ValueError:
        return _private_response({"error": "Test checkout needs a valid Mollie test API key."}, 503)
    except (httpx.HTTPError, httpx.InvalidURL):
        return _private_response(
            {"error": "Mollie test checkout is temporarily unavailable. Please try again."}, 502
        )

    return _private_response({"mode": "test", "checkout_url": checkout_url}, 201)
