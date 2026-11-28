"""Local provider desk for the fictional subscription pilot."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys

from .accounts import account_database
from .map_server import offer_repository
from .practice_settlement import operate


def add_arguments(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    practice = commands.add_parser(
        "practice", help="Reconcile fictional payments and close practice offers"
    )
    actions = practice.add_subparsers(dest="action", required=True)
    actions.add_parser("report", help="List all payment matches and exceptions")
    event = actions.add_parser("payment", help="Record a simulated provider event")
    event.add_argument("reference")
    event.add_argument("payment_id")
    event.add_argument("event_id")
    event.add_argument("kind", choices=("cleared", "reversed"))
    event.add_argument("amount_minor", type=int, help="Amount in euro cents")
    event.set_defaults(currency="EUR")
    for name in ("close", "snapshot", "allotments"):
        command = actions.add_parser(name)
        command.add_argument("project_id")
        command.add_argument("version", type=int)
        if name == "close":
            command.add_argument("decision", choices=("successful", "unsuccessful"))
    funds = actions.add_parser("return", help="Confirm a simulated return of collected funds")
    funds.add_argument("reference")
    funds.add_argument("event_id")
    funds.add_argument("amount_minor", type=int)


def run(args: argparse.Namespace) -> int:
    data = {key: val for key, val in vars(args).items() if key not in {"command", "action"}}
    try:
        repository = offer_repository()
        with account_database() as db:
            db.execute(
                "BEGIN"
                if args.action in {"report", "snapshot", "allotments"}
                else "BEGIN IMMEDIATE"
            )
            result, status = operate(db, repository, args.action, data)
    except (ValueError, OSError, sqlite3.Error) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2), file=sys.stdout if status < 400 else sys.stderr)
    return int(status >= 400)
