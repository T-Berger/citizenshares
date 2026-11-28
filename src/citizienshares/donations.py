"""Create one fixed, fictional Mollie test donation from the website."""

from __future__ import annotations

import os
from urllib.parse import urlsplit

import httpx
from werkzeug.wrappers import Request, Response

from citizienshares.responses import json_response
from citizienshares.sandbox import create_test_link, example_donation

CHECKOUT_PATH = "/api/v1/donations/checkout"
DONATION_RETURN_URL = "https://citizenshares-production.up.railway.app/donate"
NO_ENABLED_METHODS = "No payment methods are enabled for this profile."


def _error_detail(response: httpx.Response) -> str:
    if response.status_code == 422:
        try:
            match response.json():
                case {"detail": str(detail)}:
                    return detail
        except ValueError:
            pass
    return ""


def _hosted_checkout(client: httpx.Client, api_key: str) -> str:
    try:
        return create_test_link(client, api_key)
    except httpx.HTTPStatusError as error:
        if not _error_detail(error.response).startswith(NO_ENABLED_METHODS):
            raise

    # The Payments API can offer default test methods before the profile enables one.
    payment = example_donation()
    del payment["reusable"]
    payment["redirectUrl"] = DONATION_RETURN_URL
    response = client.post(
        "https://api.mollie.com/v2/payments",
        headers={"Authorization": f"Bearer {api_key}"},
        json=payment,
    )
    response.raise_for_status()
    match response.json():
        case {
            "mode": "test",
            "amount": amount,
            "_links": {"checkout": {"href": str(link)}},
        } if amount == payment["amount"]:
            checkout = urlsplit(link)
            if (
                checkout.scheme == "https"
                and checkout.netloc == "www.mollie.com"
                and checkout.path.startswith("/checkout/")
            ):
                return link
    raise httpx.RemoteProtocolError("Mollie did not return the expected test checkout.")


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
            {"error": "Mollie test checkout is not configured yet. Please try again later."},
            503,
        )

    try:
        with httpx.Client(timeout=10) as client:
            checkout_url = _hosted_checkout(client, api_key)
    except httpx.HTTPStatusError as error:
        if _error_detail(error.response).startswith(
            (NO_ENABLED_METHODS, "No suitable payment methods found.")
        ):
            return _private_response(
                {"error": "Mollie has no payment method available for this €5 test donation."},
                503,
            )
        return _private_response({"error": "Mollie could not start this test checkout."}, 502)
    except ValueError:
        return _private_response({"error": "Test checkout needs a valid Mollie test API key."}, 503)
    except (httpx.HTTPError, httpx.InvalidURL):
        return _private_response(
            {"error": "Mollie test checkout is temporarily unavailable. Please try again."}, 502
        )

    return _private_response({"mode": "test", "checkout_url": checkout_url}, 201)
