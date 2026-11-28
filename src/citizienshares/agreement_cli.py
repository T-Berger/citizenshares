"""Appoint the fictional agreement roles and publish verified test-chain decisions."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys

from . import practice_agreements
from .accounts import account_database
from .map_server import offer_repository


def add_arguments(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    cmd = commands.add_parser(
        "agreement", help="Publish local-chain decisions and evidence fingerprints"
    )
    actions = cmd.add_subparsers(dest="action", required=True)
    for name in ("appoint", *sorted(practice_agreements.ISSUER | practice_agreements.REVIEWER)):
        action = actions.add_parser(name)
        action.add_argument("project")
        action.add_argument("version", type=int)
        if name != "appoint":
            action.add_argument("reference")
            action.add_argument("reason", help="Short public explanation")
        if name == "submit":
            action.add_argument(
                "--evidence", required=True, help="SHA-256 of the off-chain evidence"
            )
        if name in ("dispute", "resolve"):
            action.add_argument(
                "--decision", required=True, help="Public reference of the review decision"
            )


def run(args: argparse.Namespace) -> int:
    repo = offer_repository()
    try:
        with account_database() as db:
            db.execute("BEGIN IMMEDIATE")
            if args.action == "appoint":
                terms = repo.offer(args.project, str(args.version))
                if terms is None:
                    raise ValueError("Choose an archived offer.")
                practice_agreements.configure(
                    db,
                    terms,
                    os.environ.get("PRACTICE_ISSUER_KEY", ""),
                    os.environ.get("PRACTICE_REVIEWER_KEY", ""),
                )
                result = {"project": args.project, "version": args.version, "configured": True}
            else:
                name = (
                    "PRACTICE_ISSUER_KEY"
                    if args.action in practice_agreements.ISSUER
                    else "PRACTICE_REVIEWER_KEY"
                )
                result = practice_agreements.publish(
                    db,
                    repo,
                    args.project,
                    args.version,
                    os.environ.get(name, ""),
                    args.action,
                    args.reference,
                    args.reason,
                    getattr(args, "decision", ""),
                    getattr(args, "evidence", ""),
                )
    except (ValueError, sqlite3.Error) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0
