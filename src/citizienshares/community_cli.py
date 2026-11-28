"""Publish and maintain simulated community activities from the trusted local organizer desk."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import community
from .accounts import account_database
from .map_server import offer_repository


def add_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    desk = commands.add_parser(
        "community", help="Publish village meetings, volunteer tasks and advisory polls"
    )
    actions = desk.add_subparsers(dest="activity", required=True)
    meeting = actions.add_parser("meeting", help="Publish a meeting")
    move = actions.add_parser("reschedule", help="Change a meeting time and publish a dated notice")
    cancel = actions.add_parser("cancel", help="Cancel a meeting and publish a dated notice")
    task = actions.add_parser(
        "volunteer", help="Publish a task for a designated resident coordinator"
    )
    poll = actions.add_parser("poll", help="Publish an advisory poll")
    close = actions.add_parser("close-poll", help="Close a poll and publish aggregate counts")
    respond = actions.add_parser("respond", help="Publish the organizer response to a closed poll")
    actions.add_parser("purge-contacts", help="Delete expired volunteer contact records")
    for parser in (meeting, move, cancel, task, poll, close, respond):
        parser.add_argument("project", help="Directory project ID")
    for parser in (move, cancel, close, respond):
        parser.add_argument("id", type=int, help="Published meeting or poll ID")
    for parser in (meeting, move, task):
        parser.add_argument(
            "--starts",
            required=True,
            help="ISO local time with offset, e.g. 2030-04-20T17:00+02:00",
        )
        parser.add_argument("--zone", required=True, help="IANA time zone, e.g. Europe/Berlin")
    for parser in (move, cancel):
        parser.add_argument("--notice", required=True)
    for field in ("title", "venue", "accessibility", "contact"):
        meeting.add_argument("--" + field, required=True)
    task.add_argument("--task", required=True)
    task.add_argument("--coordinator", required=True, help="Existing registered resident username")
    task.add_argument("--places", type=int, required=True)
    poll.add_argument("--question", required=True)
    poll.add_argument("--option", action="append", required=True, help="Repeat for each option")
    respond.add_argument("--response", required=True)


def _start(args: argparse.Namespace, now: int) -> int:
    value = datetime.fromisoformat(args.starts)
    zone = ZoneInfo(args.zone)
    if value.tzinfo is None or value.utcoffset() != value.astimezone(zone).utcoffset():
        raise ValueError("The start time must include the correct UTC offset for the named zone.")
    start = int(value.timestamp())
    if start <= now:
        raise ValueError("Choose a start time in the future.")
    return start


def _text(value: str) -> str:
    value = value.strip()
    if not value or len(value) > 1000 or not value.isprintable():
        raise ValueError("Use 1–1,000 printable characters for each public text field.")
    return value


def publish(db: sqlite3.Connection, args: argparse.Namespace, now: int) -> str:
    activity = args.activity
    if activity == "purge-contacts":
        return f"Expired contact records deleted: {community.purge_contacts(db, now)}."
    project = args.project
    if activity == "meeting":
        start = _start(args, now)
        cursor = db.execute(
            "INSERT INTO village_meetings(project,title,starts,zone,venue,accessibility,contact) "
            "VALUES (?,?,?,?,?,?,?)",
            (
                project,
                _text(args.title),
                start,
                args.zone,
                _text(args.venue),
                _text(args.accessibility),
                _text(args.contact),
            ),
        )
        return f"Meeting {cursor.lastrowid} published."
    if activity in {"reschedule", "cancel"}:
        meeting = db.execute(
            "SELECT starts,zone,cancelled FROM village_meetings WHERE project=? AND id=?",
            (project, args.id),
        ).fetchone()
        if not meeting or meeting["cancelled"]:
            raise ValueError("Choose a published meeting that is still scheduled.")
        notice = _text(args.notice)
        if activity == "cancel":
            db.execute("UPDATE village_meetings SET cancelled=1 WHERE id=?", (args.id,))
        else:
            start = _start(args, now)
            earlier = datetime.fromtimestamp(meeting["starts"], ZoneInfo(meeting["zone"]))
            revised = datetime.fromtimestamp(start, ZoneInfo(args.zone))
            notice = f"{earlier:%d %b %Y %H:%M %Z} → {revised:%d %b %Y %H:%M %Z}. {notice}"
            db.execute(
                "UPDATE village_meetings SET starts=?,zone=? WHERE id=?",
                (start, args.zone, args.id),
            )
        db.execute(
            "INSERT INTO village_meeting_notices(meeting,posted,notice) VALUES(?,?,?)",
            (args.id, now, notice),
        )
        return f"Meeting {args.id} updated."
    if activity == "volunteer":
        coordinator = db.execute(
            "SELECT id FROM users WHERE username=?", (args.coordinator,)
        ).fetchone()
        if not coordinator or not 1 <= args.places <= 10000:
            raise ValueError("Choose a registered coordinator and 1–10,000 places.")
        start = _start(args, now)
        cursor = db.execute(
            "INSERT INTO village_tasks(project,task,starts,zone,coordinator,places,delete_after) "
            "VALUES(?,?,?,?,?,?,?)",
            (
                project,
                _text(args.task),
                start,
                args.zone,
                coordinator["id"],
                args.places,
                start + 7 * 86400,
            ),
        )
        return f"Volunteer task {cursor.lastrowid} published."
    if activity == "poll":
        options = [_text(value) for value in args.option]
        if not 2 <= len(options) <= 10 or len({v.casefold() for v in options}) != len(options):
            raise ValueError("Provide 2–10 distinct poll options.")
        cursor = db.execute(
            "INSERT INTO village_polls(project,question,options) VALUES(?,?,?)",
            (project, _text(args.question), json.dumps(options)),
        )
        return f"Advisory poll {cursor.lastrowid} published."
    if activity == "close-poll":
        updated = db.execute(
            "UPDATE village_polls SET closed=COALESCE(closed,?) WHERE project=? AND id=?",
            (now, project, args.id),
        )
        if not updated.rowcount:
            raise ValueError("Choose a published poll for this project.")
        return f"Advisory poll {args.id} closed."
    updated = db.execute(
        "UPDATE village_polls SET response=?,responded=? "
        "WHERE project=? AND id=? AND closed IS NOT NULL",
        (_text(args.response), now, project, args.id),
    )
    if not updated.rowcount:
        raise ValueError("Choose a closed poll for this project.")
    return f"Organizer response published for poll {args.id}."


def run(args: argparse.Namespace) -> int:
    try:
        if args.activity != "purge-contacts":
            project = offer_repository().project_detail(args.project)
            if project is None:
                raise ValueError("Choose a project in the directory.")
            if (
                args.activity in {"meeting", "volunteer", "poll"}
                and project.get("source") == "public_reference"
            ):
                raise ValueError(
                    "Choose an illustrative project or resident proposal for this activity."
                )
        with account_database() as db:
            db.execute("BEGIN IMMEDIATE")
            message = publish(db, args, int(time.time()))
    except (ValueError, OverflowError, OSError, sqlite3.Error, ZoneInfoNotFoundError) as error:
        print(error, file=sys.stderr)
        return 1
    print(message)
    return 0
