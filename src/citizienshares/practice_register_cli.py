"""Local registrar operations for the fictional shareholder sandbox."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

from . import practice_register as register
from . import practice_reporting
from .accounts import account_database
from .map_server import offer_repository
from .offer_repository import Record


def register_commands(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = commands.add_parser(
        "practice-register", help="Record fictional shares and issuer reports"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    actions_and_fields = {
        "configure": (("cap", int),),
        "issue": (),
        "transfer": (("reference", str), ("source", str), ("destination", str), ("units", int)),
        "correct": (("reference", str), ("original", str)),
        "reconcile": (("username", str), ("issuer_units", int)),
        "publish": (("kind", str), ("reference", str), ("notice_file", Path)),
    }
    for action, fields in actions_and_fields.items():
        sub = actions.add_parser(action)
        sub.add_argument("project_id")
        sub.add_argument("version", type=int)
        for name, field_type in fields:
            sub.add_argument(name, type=field_type)


def run(args: argparse.Namespace) -> int:
    key = os.environ.get("CITIZENSHARES_PRACTICE_REGISTRAR_KEY", "")
    try:
        terms = register.class_terms(offer_repository(), args.project_id, args.version)
        with account_database() as db:
            db.execute("BEGIN IMMEDIATE")
            result = _operate(db, terms, key, args, int(time.time()))
    except (ValueError, OSError, sqlite3.Error) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


def _operate(
    db: sqlite3.Connection, terms: Record, key: str, args: argparse.Namespace, now: int
) -> Record:
    match args.action:
        case "configure":
            return register.configure(db, terms, args.cap, key)
        case "issue":
            return register.issue(db, terms, key, now)
        case "transfer":
            return register.transfer(
                db, terms, key, args.reference, args.source, args.destination, args.units, now
            )
        case "correct":
            return register.correct(db, terms, key, args.reference, args.original, now)
        case "reconcile":
            return register.reconcile(db, terms, key, args.username, args.issuer_units, now)
        case "publish":
            data = json.loads(args.notice_file.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("The issuer notice must be one JSON object.")
            return practice_reporting.publish(db, terms, key, args.kind, args.reference, data, now)
        case _:
            raise ValueError("Unknown registrar instruction.")
