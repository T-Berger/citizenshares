"""Preview a village donation or create a single-use Mollie test checkout."""

import argparse
import json
import os
import sys

import httpx

LINKS_ENDPOINT = "https://api.mollie.com/v2/payment-links"


def example_donation() -> dict[str, object]:
    return {
        "description": "Village hall roof repair (test donation)",
        "amount": {"currency": "EUR", "value": "5.00"},
        "reusable": False,
    }


def create_test_link(client: httpx.Client, api_key: str) -> str:
    if not api_key.startswith("test_") or not api_key.removeprefix("test_").isalnum():
        raise ValueError("Set MOLLIE_TEST_API_KEY to a Mollie test API key.")

    response = client.post(
        LINKS_ENDPOINT,
        headers={"Authorization": f"Bearer {api_key}"},
        json=example_donation(),
    )
    response.raise_for_status()
    match response.json():
        case {"mode": "test", "_links": {"paymentLink": {"href": str(link)}}} if link.startswith(
            "https://"
        ):
            return link
        case _:
            raise ValueError("Mollie did not return a test checkout link.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview", help="Print the example request offline")
    commands.add_parser("checkout", help="Create a €5.00 single-use test payment link")
    args = parser.parse_args()
    if args.command == "preview":
        print(json.dumps(example_donation(), indent=2))
        return 0

    try:
        with httpx.Client(timeout=10) as client:
            link = create_test_link(client, os.environ.get("MOLLIE_TEST_API_KEY", ""))
    except httpx.HTTPStatusError as error:
        print(f"Mollie returned HTTP {error.response.status_code}.", file=sys.stderr)
        return 1
    except httpx.RequestError:
        print("Could not reach Mollie. Check the test dashboard before retrying.", file=sys.stderr)
        return 1
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(link)
    return 0
