"""Explore the village map, view fictional share offers or try a Mollie test donation."""

import argparse
import json
import os
import sys
from urllib.parse import urlsplit

import httpx

LINKS_ENDPOINT = "https://api.mollie.com/v2/payment-links"
NO_PAYMENT_METHODS_ENABLED = "no_payment_methods_enabled"


def example_donation() -> dict[str, object]:
    return {
        "description": "Village hall roof repair (test donation)",
        "amount": {"currency": "EUR", "value": "5.00"},
        "reusable": False,
    }


def valid_test_key(api_key: str) -> bool:
    return api_key.isascii() and api_key.startswith("test_") and api_key[5:].isalnum()


def payment_method_setup_message(error: Exception) -> str | None:
    if not isinstance(error, httpx.HTTPStatusError) or error.response.status_code != 422:
        return None
    try:
        body = error.response.json()
    except (ValueError, RecursionError):
        return None
    if isinstance(body, dict) and body.get("detail") == (
        "No payment methods are enabled for this profile. Enable one in your profile settings page."
    ):
        return (
            "To open test checkout, the site owner must enable a payment method "
            "in Mollie's profile settings."
        )
    return None


def create_test_link(client: httpx.Client, api_key: str) -> str:
    if not valid_test_key(api_key):
        raise ValueError("Set MOLLIE_TEST_API_KEY to a Mollie test API key.")

    response = client.post(
        LINKS_ENDPOINT,
        headers={"Authorization": f"Bearer {api_key}"},
        json=example_donation(),
    )
    response.raise_for_status()
    match response.json():
        case {"mode": "test", "_links": {"paymentLink": {"href": str(link)}}} if (
            urlsplit(link).scheme == "https"
            and urlsplit(link).hostname == "payment-links.mollie.com"
        ):
            return link
        case _:
            raise ValueError("Mollie did not return a test checkout link.")


def main() -> int:
    from . import agreement_cli, charity_cli, community_cli, practice_cli, practice_register_cli

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview", help="Print the example request offline")
    commands.add_parser("checkout", help="Create a €5.00 single-use test payment link")
    serve = commands.add_parser(
        "serve", aliases=["map"], help="Serve the local village map and offer pages"
    )
    serve.add_argument("--port", type=int, default=8000, help="Local port (default 8000)")
    serve.add_argument(
        "--organizer", action="store_true", help="Enable offer publishing on this trusted computer"
    )
    agreement_cli.add_arguments(commands)
    commands.add_parser("rehearse", help="Run the complete fictional pilot in temporary storage")
    charity_cli.add_arguments(commands)
    community_cli.add_parser(commands)
    practice_register_cli.register_commands(commands)
    practice_cli.add_arguments(commands)
    args = parser.parse_args()
    if args.command == "rehearse":
        from .pilot_rehearsal import run

        return run()
    if args.command == "agreement":
        return agreement_cli.run(args)
    if args.command == "charity":
        return charity_cli.run(args)
    if args.command == "community":
        return community_cli.run(args)
    if args.command == "practice-register":
        return practice_register_cli.run(args)
    if args.command == "practice":
        return practice_cli.run(args)
    if args.command in {"serve", "map"}:
        from .map_server import serve_map

        if not 0 <= args.port <= 65535:
            serve.error("--port must be between 0 and 65535")
        return serve_map(args.port, organizer=args.organizer)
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


if __name__ == "__main__":
    raise SystemExit(main())
