"""Store the village catalog and immutable published offer versions in SQLite."""

import json
import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

type Record = dict[str, Any]

TEXT_FIELDS = (
    "project_name",
    "offer_id",
    "issuer",
    "signatory",
    "share_class",
    "revenue_model",
    "use_of_proceeds",
    "fees",
    "missed_minimum",
    "risk",
    "voting",
    "dividends",
    "dilution",
    "transfer",
)
INTEGER_FIELDS = (
    "version",
    "unit_price_minor",
    "minimum_units",
    "minimum_raise_minor",
    "target_minor",
)


def positive_integer(value: object) -> bool:
    # The browser reads published JSON as JavaScript numbers before calculating costs.
    return type(value) is int and 0 < value < 2**53


def has_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def read_offer(source: Path, project_id: str, version: int) -> Record:
    record = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("project_id") != project_id:
        raise ValueError(f"Invalid project identity in {source}")
    if record.get("version") != version or record.get("currency") != "EUR":
        raise ValueError(f"Invalid offer version or currency in {source}")
    for field in TEXT_FIELDS:
        if not has_text(record.get(field)):
            raise ValueError(f"Missing offer text {field} in {source}")
    for field in INTEGER_FIELDS:
        if not positive_integer(record.get(field)):
            raise ValueError(f"Invalid offer quantity {field} in {source}")
    if (
        record["minimum_units"] * record["unit_price_minor"] > record["target_minor"]
        or record["minimum_raise_minor"] > record["target_minor"]
    ):
        raise ValueError(f"Offer minimum exceeds target in {source}")
    milestones = record.get("milestones")
    if not isinstance(milestones, list) or not milestones or not all(map(has_text, milestones)):
        raise ValueError(f"Missing or invalid milestones in {source}")
    dates = []
    for field in ("published_on", "closes_on"):
        value = record.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError(f"Invalid {field} in {source}")
        dates.append(date.fromisoformat(value))
    if dates[0] > dates[1]:
        raise ValueError(f"Closing date precedes publication in {source}")
    return record


def encode_record(record: Record) -> str:
    return json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False)


class OfferRepository:
    def __init__(self, database: Path | None, catalog: Path, offers: Path) -> None:
        self._temporary: TemporaryDirectory[str] | None = None
        if database is None:
            self._temporary = TemporaryDirectory(prefix="citizenshares-")
            database = Path(self._temporary.name) / "offers.sqlite3"
        self.database = database.resolve()
        self.database.parent.mkdir(parents=True, exist_ok=True)
        projects = json.loads(catalog.read_text(encoding="utf-8"))
        if not isinstance(projects, list):
            raise ValueError(f"Expected a project array in {catalog}")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY, position INTEGER, publishes_offer INTEGER NOT NULL,
                    record TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS offer_versions (
                    project_id TEXT NOT NULL REFERENCES projects(project_id),
                    version INTEGER NOT NULL CHECK(version > 0),
                    record TEXT NOT NULL,
                    PRIMARY KEY (project_id, version)
                )
            """)
            db.execute("""
                CREATE VIEW IF NOT EXISTS current_offers AS
                SELECT v.project_id, v.version, v.record FROM offer_versions v
                JOIN projects p USING (project_id)
                WHERE p.position IS NOT NULL AND p.publishes_offer
                  AND v.version = (SELECT MAX(version) FROM offer_versions
                                   WHERE project_id = v.project_id)
            """)
            # Unlist projects omitted by this release while retaining every published version.
            db.execute("UPDATE projects SET position = NULL")
            seen: set[str] = set()
            for position, project in enumerate(projects):
                project_id = project.get("id") if isinstance(project, dict) else None
                if not isinstance(project_id, str) or not re.fullmatch(
                    r"[a-zA-Z0-9_-]+", project_id
                ):
                    raise ValueError(f"Invalid project ID in {catalog}")
                if project_id in seen:
                    raise ValueError(f"Duplicate project ID {project_id} in {catalog}")
                seen.add(project_id)
                if "offer_version" in project and not positive_integer(project["offer_version"]):
                    raise ValueError(f"Invalid offer_version for {project_id}")
                current_version = project.pop("offer_version", 0)
                db.execute(
                    """INSERT INTO projects (project_id, position, publishes_offer, record)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(project_id) DO UPDATE SET
                           position = excluded.position, publishes_offer = excluded.publishes_offer,
                           record = excluded.record""",
                    (project_id, position, bool(current_version), encode_record(project)),
                )
                offer_id = None
                for version in range(1, current_version + 1):
                    source = offers / project_id / f"{version}.json"
                    offer = read_offer(source, project_id, version)
                    if offer_id is not None and offer_id != offer["offer_id"]:
                        raise ValueError(f"Offer ID changed between versions for {project_id}")
                    offer_id = offer["offer_id"]
                    payload = encode_record(offer)
                    stored = db.execute(
                        "SELECT record FROM offer_versions WHERE project_id = ? AND version = ?",
                        (project_id, version),
                    ).fetchone()
                    if stored is None:
                        db.execute(
                            "INSERT INTO offer_versions (project_id, version, record) "
                            "VALUES (?, ?, ?)",
                            (project_id, version, payload),
                        )
                    elif stored[0] != payload:
                        raise ValueError(f"Published offer {project_id} version {version} changed")

    def projects(self) -> list[Record]:
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute("""
                SELECT p.record, o.version FROM projects p
                LEFT JOIN current_offers o USING (project_id)
                WHERE p.position IS NOT NULL
                ORDER BY p.position, p.project_id
            """)
            catalog = []
            for payload, version in rows:
                project = json.loads(payload)
                if version is not None:
                    project["offer_version"] = version
                catalog.append(project)
            return catalog

    def current_offers(self) -> list[Record]:
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute("""
                SELECT o.record FROM projects p JOIN current_offers o USING (project_id)
                ORDER BY p.position, p.project_id
            """)
            return [json.loads(row[0]) for row in rows]

    def offer(self, project_id: str, version: str | None = None) -> Record | None:
        with closing(sqlite3.connect(self.database)) as db:
            if version is None:
                row = db.execute(
                    "SELECT record FROM current_offers WHERE project_id = ?", (project_id,)
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT record FROM offer_versions WHERE project_id = ? AND version = ?",
                    (project_id, version),
                ).fetchone()
        return json.loads(row[0]) if row is not None else None
