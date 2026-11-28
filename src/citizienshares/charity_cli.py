"""Trusted local organizer controls for the fictional charity desk."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys

from . import charity
from .accounts import account_database


def add_arguments(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = commands.add_parser("charity", help="Rehearse a fictional charity appeal")
    parser.add_argument("--project", default="mill-roof", help="Project with a published appeal")
    actions = parser.add_subparsers(dest="charity_action", required=True)
    actions.add_parser("statement", help="Show this appeal’s separate statement")
    readiness = actions.add_parser("readiness", help="Inspect or edit fictional recipient evidence")
    for name in ("national-review", "registration", "provider-acceptance"):
        readiness.add_argument("--" + name, help="Sample reference (empty string clears it)")
    for name in ("payments-enabled", "settlements-enabled"):
        readiness.add_argument("--" + name, action=argparse.BooleanOptionalAction)
    start = actions.add_parser("checkout", help="Create or recover a €5 practice checkout")
    start.add_argument(
        "--key", required=True, help="Random persistent checkout key (32–128 characters)"
    )
    for action in ("pay", "abandon"):
        command = actions.add_parser(action, help=f"Simulate {action} for a saved checkout")
        command.add_argument("--key", required=True)
    reconcile = actions.add_parser(
        "reconcile", help="Read the simulated provider’s gift record again"
    )
    reconcile.add_argument("--reference", required=True)
    adjustment = actions.add_parser("adjust", help="Record a provider refund or chargeback")
    adjustment.add_argument("--reference", required=True)
    adjustment.add_argument("--adjustment-id", required=True)
    adjustment.add_argument("--kind", choices=("refund", "chargeback"), required=True)
    adjustment.add_argument("--amount-minor", type=int, required=True, help="Euro cents")
    adjustment.add_argument("--state", choices=("pending", "confirmed"), required=True)


def run(args: argparse.Namespace) -> int:
    action, project = args.charity_action, args.project
    try:
        with account_database() as db:
            db.execute("BEGIN IMMEDIATE")
            if action == "statement":
                result = charity.statement(db, project)
            elif action == "readiness":
                changes = {
                    field: getattr(args, field)
                    for field in (
                        "national_review",
                        "registration",
                        "provider_acceptance",
                        "payments_enabled",
                        "settlements_enabled",
                    )
                    if getattr(args, field) is not None
                }
                result = (
                    charity.set_readiness(db, project, changes)
                    if changes
                    else charity.readiness(db, project)
                )
            elif action == "checkout":
                result = charity.checkout(db, project, args.key)
            elif action in ("pay", "abandon"):
                result = charity.simulate_checkout(
                    db, project, args.key, "paid" if action == "pay" else "abandoned"
                )
            else:
                project_gift = db.execute(
                    "SELECT 1 FROM charity_gifts WHERE reference=? AND project_id=?",
                    (args.reference, project),
                ).fetchone()
                if project_gift is None:
                    raise ValueError("Practice gift not found on this appeal.")
                if action == "reconcile":
                    result = charity.confirm_payment(db, args.reference)
                else:
                    result = charity.adjust(
                        db,
                        args.reference,
                        args.adjustment_id,
                        args.kind,
                        args.amount_minor,
                        args.state,
                    )
    except (sqlite3.Error, OSError):
        print(
            "The local charity ledger is unavailable. Check the configured data directory.",
            file=sys.stderr,
        )
        return 1
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0
